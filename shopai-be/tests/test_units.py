import pytest

from app.routers.orders import mask_address, mask_name, mask_phone
from app.schemas.chat import ChatMessage, ChatMode
from app.services import chat_service
from app.services.conversation_store import MemoryConversationStore
from app.text import fold, matches_search, tokens


def test_fold_and_tokens():
    assert fold("Đồng hồ THÔNG MINH") == "dong ho thong minh"
    assert tokens("Tai nghe dưới 500K!") == ["tai", "nghe", "duoi", "500k"]


def test_matches_search_uses_word_prefixes():
    product = {"name": "Áo thun CottonFlex basic", "tags": ["ao thun"], "category": "Thời trang"}
    assert matches_search(product, "áo")
    assert matches_search(product, "thoi trang")
    assert not matches_search(product, "hun")  # không khớp giữa từ


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        ("tai nghe dưới 500k", 500_000),
        ("tầm 1tr", 1_000_000),
        ("khoảng 1,5 triệu", 1_500_000),
        ("dưới 300.000đ", 300_000),
        ("ngân sách 250000 vnd", 250_000),
        ("kiểm tra đơn OD1001", None),
        ("gọi 0901234567", None),
        ("xin chào", None),
    ],
)
def test_find_budget(message, expected):
    assert chat_service.find_budget(message) == expected


def test_product_keywords_skip_colors_and_stopwords():
    assert chat_service.product_keywords("Cái màu đen còn hàng không?") == []
    assert chat_service.product_keywords("đèn bàn học") == ["den", "hoc"]


@pytest.mark.parametrize(
    ("function", "value", "expected"),
    [
        (mask_phone, "0901001001", "090****001"),
        (mask_phone, "123", "***"),
        (mask_address, "12 Nguyen Trai, Quan 1, TP.HCM", "***, TP.HCM"),
        (mask_address, "Ha Noi", "***"),
        (mask_name, "Nguyen Van An", "N. V. An"),
        (mask_name, "An", "A***"),
    ],
)
def test_masking(function, value, expected):
    assert function(value) == expected


def test_memory_store_evicts_oldest_conversation(mock_only, monkeypatch):
    monkeypatch.setenv("CHAT_MAX_CONVERSATIONS", "2")
    chat_service.get_settings.cache_clear()
    store = MemoryConversationStore()
    first, _ = store.load(None, ChatMode.WITH_CONTEXT)
    store.append(first, [ChatMessage(role="user", content="a")])
    second, _ = store.load(None, ChatMode.WITH_CONTEXT)
    third, _ = store.load(None, ChatMode.WITH_CONTEXT)
    assert store.load(second, ChatMode.WITH_CONTEXT)[0] == second
    assert store.load(third, ChatMode.WITH_CONTEXT)[0] == third
    # Hội thoại đầu tiên đã bị đẩy ra nên nhận id mới.
    assert store.load(first, ChatMode.WITH_CONTEXT)[0] != first
