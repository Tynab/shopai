"""Bot chăm sóc khách hàng: gọi OpenAI khi có API key, lỗi hoặc không có key thì dùng bot luật dự phòng."""

from __future__ import annotations

import logging
import re
import threading

from openai import OpenAI, OpenAIError

from app.config import get_settings
from app.schemas.chat import ChatMessage, ChatMode, ChatRequest, ChatResponse
from app.services import data_service
from app.services.conversation_store import get_store
from app.text import fold, product_haystack, tokens

logger = logging.getLogger(__name__)

ORDER_ID_PATTERN = re.compile(r"\bod\d{4,}\b")
MAX_ORDERS_IN_PROMPT = 3

# Từ thường gặp trong câu hỏi nhưng không nói gì về sản phẩm (đã bỏ dấu).
STOPWORDS = {
    "a",
    "ah",
    "ak",
    "ban",
    "bao",
    "bay",
    "cai",
    "can",
    "cho",
    "chu",
    "co",
    "con",
    "cua",
    "da",
    "di",
    "do",
    "duoc",
    "duoi",
    "gi",
    "gia",
    "giup",
    "hang",
    "hay",
    "het",
    "ho",
    "khi",
    "khoang",
    "khong",
    "ko",
    "la",
    "lam",
    "loai",
    "mau",
    "minh",
    "mot",
    "mua",
    "muon",
    "nao",
    "nay",
    "nhe",
    "nhieu",
    "nhung",
    "nua",
    "oi",
    "pham",
    "phai",
    "re",
    "san",
    "shop",
    "sp",
    "tam",
    "the",
    "thi",
    "tien",
    "tim",
    "toi",
    "tren",
    "tu",
    "va",
    "voi",
    "vay",
    "xem",
}
FOLLOW_UP_PHRASES = (
    "cai do",
    "san pham do",
    "sp do",
    "cai nay",
    "san pham nay",
    "con hang",
    "het hang",
    "gia bao nhieu",
    "bao nhieu tien",
    "mau",
    "size",
    "phien ban",
    "con khong",
)
COMMON_COLORS = ("đen", "trắng", "xanh", "đỏ", "hồng", "bạc", "xám", "vàng", "tím", "nâu", "be")

_client: OpenAI | None = None
_client_lock = threading.Lock()


def _get_client() -> OpenAI | None:
    global _client
    settings = get_settings()
    if not settings.openai_enabled:
        return None
    with _client_lock:
        if _client is None:
            _client = OpenAI(
                api_key=settings.openai_api_key,
                timeout=settings.openai_timeout,
                max_retries=1,
            )
        return _client


def reset_client() -> None:
    global _client
    with _client_lock:
        _client = None


def format_price(price: int) -> str:
    return f"{price:,}".replace(",", ".") + "đ"


# ---------------------------------------------------------------------------
# Ngữ cảnh cho mô hình
# ---------------------------------------------------------------------------


def compact_catalog(products: list[dict]) -> str:
    lines = []
    for product in products:
        lines.append(
            f"{product['id']}: {product['name']} | {product['category']} | "
            f"{format_price(product['price'])} | còn {product['stock']} | rating {product['rating']} | "
            f"phiên bản: {', '.join(product['variants']) or '-'} | tag: {', '.join(product['tags']) or '-'}"
        )
    return "\n".join(lines)


def compact_faqs(faqs: list[dict]) -> str:
    return "\n".join(f"- {faq['question']} {faq['answer']}" for faq in faqs)


def describe_order(order: dict) -> str:
    items = ", ".join(f"{item['product_name']} x{item['quantity']}" for item in order["items"])
    return (
        f'{order["id"]}: trạng thái "{order["status"]}"; sản phẩm: {items}; tổng {format_price(order["total_amount"])}'
    )


def mentioned_order_ids(message: str, history: list[ChatMessage]) -> list[str]:
    found: list[str] = []
    for text in [message, *(item.content for item in reversed(history))]:
        for match in ORDER_ID_PATTERN.findall(fold(text)):
            order_id = match.upper()
            if order_id not in found:
                found.append(order_id)
    return found[:MAX_ORDERS_IN_PROMPT]


def build_system_prompt(message: str, history: list[ChatMessage]) -> str:
    products = data_service.list_products()
    faqs = data_service.list_faqs()
    orders = [
        order for order_id in mentioned_order_ids(message, history) if (order := data_service.get_order(order_id))
    ]
    orders_text = (
        "\n".join(describe_order(order) for order in orders) or "(khách chưa nêu mã đơn nào có trong hệ thống)"
    )

    return f"""
Bạn là trợ lý chăm sóc khách hàng của ShopAI, một sàn thương mại điện tử demo.
Trả lời bằng tiếng Việt, ngắn gọn, thân thiện, dạng văn bản thường (không dùng Markdown).
Chỉ dùng thông tin trong CATALOG, FAQ và ĐƠN HÀNG dưới đây; không bịa sản phẩm, giá, tồn kho hay chính sách.
Nếu không có thông tin, nói rõ là chưa có và gợi ý khách liên hệ shop.
Không tiết lộ tên, số điện thoại hay địa chỉ của khách hàng. Chỉ trả lời các chủ đề liên quan tới mua sắm tại ShopAI.
Nếu khách hỏi mơ hồ, hỏi lại một câu cho rõ. Khi gợi ý, chọn tối đa 3 sản phẩm phù hợp và nêu giá.

CATALOG:
{compact_catalog(products)}

FAQ:
{compact_faqs(faqs)}

ĐƠN HÀNG KHÁCH NHẮC TỚI:
{orders_text}
""".strip()


def call_openai(message: str, history: list[ChatMessage]) -> str | None:
    client = _get_client()
    if client is None:
        return None

    settings = get_settings()
    messages = [{"role": "system", "content": build_system_prompt(message, history)}]
    messages.extend({"role": item.role, "content": item.content} for item in history)
    messages.append({"role": "user", "content": message})

    options: dict = {"max_completion_tokens": settings.openai_max_output_tokens}
    if settings.openai_reasoning_effort:
        options["reasoning_effort"] = settings.openai_reasoning_effort

    try:
        response = client.chat.completions.create(model=settings.openai_model, messages=messages, **options)
    except OpenAIError:
        logger.exception("OpenAI request failed, using fallback bot")
        return None

    content = (response.choices[0].message.content or "").strip() if response.choices else ""
    if not content:
        logger.warning("OpenAI returned an empty answer, using fallback bot")
        return None
    return content


# ---------------------------------------------------------------------------
# Bot luật dự phòng
# ---------------------------------------------------------------------------


def _has_any(text: str, phrases: tuple[str, ...] | list[str]) -> bool:
    return any(re.search(rf"(?<!\w){re.escape(phrase)}(?!\w)", text) for phrase in phrases)


def product_keywords(message: str) -> list[str]:
    keywords = []
    for original in re.findall(r"\w+", message.lower()):
        word = fold(original)
        if (
            original in COMMON_COLORS  # "đen" là màu, không phải "đèn"
            or word in STOPWORDS
            or ORDER_ID_PATTERN.fullmatch(word)
            or re.fullmatch(r"\d+([.,]\d+)?(k|tr|m|d)?", word)
        ):
            continue
        keywords.extend(tokens(word))
    return keywords


def rank_products(message: str, products: list[dict]) -> list[dict]:
    keywords = product_keywords(message)
    if not keywords:
        return []
    scored = []
    for product in products:
        haystack = f" {product_haystack(product, include_description=False)}"
        score = sum(1 for word in keywords if f" {word}" in haystack)
        if score:
            scored.append((score, product))
    scored.sort(key=lambda item: (-item[0], -item[1]["sold_count"], item[1]["id"]))
    best = scored[0][0] if scored else 0
    # Chỉ giữ các sản phẩm khớp nhiều từ khóa nhất để "tai nghe" không kéo theo mọi thứ có chữ "tai".
    return [product for score, product in scored if score == best]


def find_budget(message: str) -> int | None:
    text = fold(message)
    match = re.search(r"(\d+(?:[.,]\d+)?)\s*(k|nghin|ngan|tr|trieu|cu)(?!\w)", text)
    if match:
        amount = float(match.group(1).replace(",", "."))
        multiplier = 1000 if match.group(2) in {"k", "nghin", "ngan"} else 1_000_000
        return int(amount * multiplier)

    match = re.search(r"(?<![\w.,])(\d{1,3}(?:[.,]\d{3})+|\d{5,9})\s*(?:d|dong|vnd)?(?![\w.,])", text)
    if match:
        return int(re.sub(r"[.,]", "", match.group(1)))
    return None


def find_last_product(history: list[ChatMessage], products: list[dict]) -> dict | None:
    """Sản phẩm được nhắc gần nhất; trong một tin nhắn, lấy sản phẩm xuất hiện đầu tiên."""
    for message in reversed(history):
        content = message.content.lower()
        positions = [
            (content.find(product["name"].lower()), product)
            for product in products
            if product["name"].lower() in content
        ]
        positions += [
            (match.start(), product)
            for product in products
            if (match := re.search(rf"\b{re.escape(product['id'].lower())}\b", content))
        ]
        if positions:
            return min(positions, key=lambda item: item[0])[1]
    return None


def asked_variant(message: str, product: dict) -> tuple[str | None, bool]:
    """Trả về (màu/phiên bản khách hỏi, sản phẩm có phiên bản đó không)."""
    lowered = message.lower()
    folded = fold(message)
    for variant in product["variants"]:
        if _has_any(lowered, [variant.lower()]):
            return variant, True
        if fold(variant) != "do" and _has_any(folded, [fold(variant)]):
            return variant, True
    for color in COMMON_COLORS:
        if _has_any(lowered, [color]):
            return color, False
    return None, False


def describe_product(product: dict, message: str) -> str:
    stock = f"còn {product['stock']} sản phẩm" if product["stock"] > 0 else "hiện đã hết hàng"
    variants = ", ".join(product["variants"])
    reply = f"{product['name']} giá {format_price(product['price'])}, {stock}."
    variant, available = asked_variant(message, product)
    if variant and available:
        reply += f" Sản phẩm có phiên bản {variant}."
    elif variant:
        reply += f" Sản phẩm không có màu {variant}, chỉ có: {variants}."
    elif variants:
        reply += f" Phiên bản: {variants}."
    return reply


def product_lines(products: list[dict]) -> str:
    return "\n".join(
        f"- {product['name']}: {format_price(product['price'])}; rating {product['rating']}; còn {product['stock']} sản phẩm"
        for product in products
    )


def fallback_reply(message: str, mode: ChatMode, history: list[ChatMessage]) -> str:
    lowered = message.lower()
    folded = fold(message)
    context = history if mode == ChatMode.WITH_CONTEXT else []

    order_match = ORDER_ID_PATTERN.search(folded)
    if order_match:
        order = data_service.get_order(order_match.group(0).upper())
        if order:
            return f"Đơn {describe_order(order)}."
        return f"Mình chưa tìm thấy đơn {order_match.group(0).upper()}. Bạn kiểm tra lại mã đơn giúp mình nhé."

    if _has_any(lowered, ["giao", "ship", "vận chuyển", "phí ship"]) or _has_any(folded, ["giao hang", "van chuyen"]):
        return "Shop giao nội thành 1-2 ngày, tỉnh thành khác 2-5 ngày. Đơn từ 499.000đ được miễn phí vận chuyển tiêu chuẩn."

    if _has_any(lowered, ["đổi", "trả hàng", "đổi trả", "hoàn tiền", "hoàn"]) or _has_any(
        folded, ["doi tra", "tra hang", "hoan tien", "doi hang"]
    ):
        return "Bạn có thể đổi trả trong 7 ngày nếu sản phẩm lỗi, sai mẫu hoặc còn nguyên tem nhãn."

    if _has_any(folded, ["bao hanh"]):
        last_product = find_last_product(context, data_service.list_products())
        if last_product and last_product["category"] == "Điện tử":
            return f"{last_product['name']} thuộc nhóm điện tử, được bảo hành 6-12 tháng tùy lỗi."
        return "Sản phẩm điện tử được bảo hành 6-12 tháng. Nhóm thời trang, làm đẹp, gia dụng hỗ trợ đổi trả theo chính sách 7 ngày."

    if _has_any(folded, ["thanh toan", "cod", "chuyen khoan"]):
        return "Shop hỗ trợ thanh toán khi nhận hàng (COD) và chuyển khoản."

    products = data_service.list_products()
    matches = rank_products(message, products)
    budget = find_budget(message)

    if budget is not None:
        candidates = matches if matches else products
        within = [product for product in candidates if product["price"] <= budget and product["stock"] > 0]
        if within:
            within.sort(key=lambda product: (-product["rating"], -product["sold_count"]))
            return f"Mình gợi ý vài sản phẩm trong tầm {format_price(budget)}:\n{product_lines(within[:3])}"
        if matches:
            cheapest = min(matches, key=lambda product: product["price"])
            return (
                f"Chưa có sản phẩm phù hợp dưới {format_price(budget)}. "
                f"Rẻ nhất là {cheapest['name']} giá {format_price(cheapest['price'])}."
            )
        return f"Chưa có sản phẩm nào dưới {format_price(budget)}."

    is_follow_up = _has_any(folded, FOLLOW_UP_PHRASES)
    if matches and is_follow_up:
        return describe_product(matches[0], message)
    if matches:
        return f"Mình tìm thấy các sản phẩm liên quan:\n{product_lines(matches[:3])}"

    if is_follow_up:
        last_product = find_last_product(context, products)
        if last_product:
            return f"Bạn đang hỏi {describe_product(last_product, message)}"
        return "Bạn đang hỏi sản phẩm nào vậy? Bạn gửi tên hoặc mã sản phẩm giúp mình nhé."

    return (
        "Mình có thể tìm sản phẩm, tư vấn theo ngân sách (ví dụ: tai nghe dưới 500k), "
        "tra đơn hàng theo mã (ví dụ: OD1001), hoặc giải đáp giao hàng, đổi trả, bảo hành."
    )


# ---------------------------------------------------------------------------
# Điểm vào
# ---------------------------------------------------------------------------


def handle_chat(payload: ChatRequest) -> ChatResponse:
    store = get_store()
    conversation_id, history = store.load(payload.conversation_id, payload.mode)
    history_for_model = history if payload.mode == ChatMode.WITH_CONTEXT else []

    reply = call_openai(payload.message, history_for_model)
    source = "openai"
    if not reply:
        reply = fallback_reply(payload.message, payload.mode, history_for_model)
        source = "fallback"

    new_messages = [
        ChatMessage(role="user", content=payload.message),
        ChatMessage(role="assistant", content=reply),
    ]
    store.append(conversation_id, new_messages)

    return ChatResponse(
        conversation_id=conversation_id,
        mode=payload.mode,
        reply=reply,
        used_context=payload.mode == ChatMode.WITH_CONTEXT,
        source=source,
        messages=[*history, *new_messages][-get_settings().chat_history_limit :],
    )
