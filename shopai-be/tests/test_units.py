import pytest

from app.schemas.chat import ChatMessage, ChatMode
from app.schemas.order import normalize_phone
from app.services import chat_service, data_service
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
        ("tai nghe dưới 500k", (None, 500_000)),
        ("tầm 1tr", (None, 1_000_000)),
        ("khoảng 1,5 triệu", (None, 1_500_000)),
        ("1tr5", (None, 1_500_000)),
        ("dưới 300.000đ", (None, 300_000)),
        ("ngân sách 250000 vnd", (None, 250_000)),
        ("giá 250000", (None, 250_000)),
        ("tai nghe trên 500k", (500_000, None)),
        ("từ 200k đến 500k", (200_000, 500_000)),
        ("500k - 200k", (200_000, 500_000)),
        ("kiểm tra đơn OD1001", None),
        ("gọi 0901234567", None),
        ("đơn hàng 12345", None),
        ("pin dự phòng 10000 mAh", None),
        ("ổ cứng 512 GB", None),
        ("xin chào", None),
    ],
)
def test_find_price_range(message, expected):
    assert chat_service.find_price_range(message) == expected


def test_product_keywords_skip_colors_and_stopwords():
    assert chat_service.product_keywords("Cái màu đen còn hàng không?") == []
    assert chat_service.product_keywords("cai mau den con hang khong") == []
    assert chat_service.product_keywords("đèn bàn học") == ["den", "hoc"]
    assert chat_service.product_keywords("bàn phím từ 500k đến 1tr") == ["phim"]


def test_memory_store_evicts_oldest_conversation(mock_only, monkeypatch):
    monkeypatch.setenv("CHAT_MAX_CONVERSATIONS", "2")
    chat_service.get_settings.cache_clear()
    store = MemoryConversationStore()
    ids = []
    for content in ("a", "b", "c"):
        conversation_id, history = store.load(None, ChatMode.WITH_CONTEXT)
        assert history == []
        store.append(conversation_id, ChatMode.WITH_CONTEXT, [ChatMessage(role="user", content=content)])
        ids.append(conversation_id)
    assert store.load(ids[1], ChatMode.WITH_CONTEXT) == (ids[1], [ChatMessage(role="user", content="b")])
    assert store.load(ids[2], ChatMode.WITH_CONTEXT)[0] == ids[2]
    # Hội thoại đầu tiên đã bị đẩy ra nên nhận id mới.
    assert store.load(ids[0], ChatMode.WITH_CONTEXT)[0] != ids[0]


def test_unsaved_conversation_is_not_created(mock_only):
    store = MemoryConversationStore()
    conversation_id, _ = store.load(None, ChatMode.WITH_CONTEXT)
    assert store.resolve_id(conversation_id) != conversation_id


def test_phone_normalization():
    assert normalize_phone("+84 901.234-567") == "0901234567"
    assert normalize_phone("84901234567") == "0901234567"
    assert normalize_phone("0901234567") == "0901234567"


def test_pool_disables_server_side_prepared_statements(mock_only, monkeypatch):
    """Bắt buộc khi đi qua Supabase pooler / PgBouncer chế độ transaction."""
    captured = {}

    class FakePool:
        check_connection = None

        def __init__(self, conninfo, **kwargs):
            captured.update(kwargs)

        def close(self):
            pass

    monkeypatch.setenv("DB_HOST", "db.example")
    monkeypatch.setenv("DB_USER", "u")
    monkeypatch.setenv("DB_DATABASE", "d")
    data_service.get_settings.cache_clear()
    monkeypatch.setattr(data_service, "ConnectionPool", FakePool)
    data_service.close_pool()
    data_service._get_pool()
    assert captured["kwargs"]["prepare_threshold"] is None
    data_service.close_pool()
