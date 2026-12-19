from types import SimpleNamespace

import pytest
from openai import OpenAIError

from app.routers import chat as chat_router
from app.services import chat_service


def send(client, message: str, mode: str = "with_context", conversation_id: str | None = None):
    payload = {"message": message, "mode": mode}
    if conversation_id:
        payload["conversation_id"] = conversation_id
    response = client.post("/api/chat", json=payload)
    assert response.status_code == 200, response.text
    return response.json()


def test_budget_question_suggests_matching_products(client):
    body = send(client, "Tôi muốn mua tai nghe dưới 500k")
    assert body["source"] == "fallback"
    assert "Tai nghe Bluetooth AirBeat S3" in body["reply"]
    assert "459.000đ" in body["reply"]


def test_budget_without_product_keyword_lists_cheap_items(client):
    reply = send(client, "có gì dưới 100k không")["reply"]
    assert "Bút gel SmoothNote" in reply


def test_follow_up_uses_context_only_in_context_mode(client):
    first = send(client, "Tôi muốn mua tai nghe dưới 500k")
    follow_up = send(client, "Cái màu đen còn hàng không?", conversation_id=first["conversation_id"])
    assert follow_up["conversation_id"] == first["conversation_id"]
    assert "Tai nghe Bluetooth AirBeat S3" in follow_up["reply"]
    assert "Đen" in follow_up["reply"]
    assert [m["role"] for m in follow_up["messages"]] == ["user", "assistant", "user", "assistant"]

    first = send(client, "Tôi muốn mua tai nghe dưới 500k", mode="without_context")
    follow_up = send(
        client, "Cái màu đen còn hàng không?", mode="without_context", conversation_id=first["conversation_id"]
    )
    assert "sản phẩm nào" in follow_up["reply"]
    assert follow_up["used_context"] is False


def test_follow_up_reports_missing_color(client):
    first = send(client, "kem chống nắng")
    reply = send(client, "có màu đỏ không", conversation_id=first["conversation_id"])["reply"]
    assert "Kem chống nắng SunCare SPF50" in reply
    assert "không có màu đỏ" in reply


def test_order_lookup_never_reveals_personal_data(client):
    reply = send(client, "Kiểm tra đơn od1001 giúp mình")["reply"]
    assert "OD1001" in reply and "Đang giao" in reply
    assert "0901001001" not in reply and "Nguyen Trai" not in reply
    assert "chưa tìm thấy đơn OD9999" in send(client, "đơn OD9999 đâu rồi")["reply"]


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        ("Shop giao hàng mấy ngày?", "nội thành 1-2 ngày"),
        ("phi ship bao nhieu", "nội thành 1-2 ngày"),
        ("Chính sách đổi trả thế nào?", "7 ngày"),
        ("doi tra the nao", "7 ngày"),
        ("bảo hành bao lâu", "6-12 tháng"),
        ("thanh toán kiểu gì", "COD"),
        ("xin chào", "OD1001"),
    ],
)
def test_faq_style_questions(client, message, expected):
    assert expected in send(client, message)["reply"]


def test_kiem_tra_is_not_mistaken_for_return_policy(client):
    assert "7 ngày" not in send(client, "kiểm tra giúp mình bàn phím")["reply"]


def test_invalid_conversation_id_starts_new_conversation(client):
    body = send(client, "xin chào", conversation_id="not-a-uuid")
    assert body["conversation_id"] != "not-a-uuid"
    assert len(body["messages"]) == 2


def test_history_is_capped(client, monkeypatch):
    monkeypatch.setenv("CHAT_HISTORY_LIMIT", "4")
    chat_service.get_settings.cache_clear()
    conversation_id = None
    for index in range(5):
        body = send(client, f"câu hỏi {index}", conversation_id=conversation_id)
        conversation_id = body["conversation_id"]
    assert len(body["messages"]) == 4
    assert body["messages"][-2]["content"] == "câu hỏi 4"


def test_message_validation(client):
    assert client.post("/api/chat", json={"message": "   "}).status_code == 422
    assert client.post("/api/chat", json={"message": "x" * 1001}).status_code == 422
    assert client.post("/api/chat", json={"message": "hi", "mode": "other"}).status_code == 422


def test_rate_limit(client):
    chat_router.limiter.limit = 2
    send(client, "xin chào")
    send(client, "xin chào")
    response = client.post("/api/chat", json={"message": "xin chào"})
    assert response.status_code == 429
    assert int(response.headers["Retry-After"]) >= 1


class FakeCompletions:
    def __init__(self, reply="Chào bạn từ OpenAI", error=None):
        self.reply = reply
        self.error = error
        self.calls = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        if self.error:
            raise self.error
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=self.reply))])


def use_fake_openai(monkeypatch, completions):
    fake = SimpleNamespace(chat=SimpleNamespace(completions=completions))
    monkeypatch.setattr(chat_service, "_get_client", lambda: fake)


def test_openai_reply_and_prompt(client, monkeypatch):
    completions = FakeCompletions()
    use_fake_openai(monkeypatch, completions)

    first = send(client, "Tai nghe AirBeat còn không?")
    assert first["source"] == "openai"
    assert first["reply"] == "Chào bạn từ OpenAI"
    second = send(client, "còn đơn OD1002 của mình?", conversation_id=first["conversation_id"])
    assert second["source"] == "openai"

    call = completions.calls[-1]
    system = call["messages"][0]["content"]
    assert call["messages"][0]["role"] == "system"
    assert "Tai nghe Bluetooth AirBeat S3" in system
    # Chỉ đơn khách nhắc tới vào prompt, không kèm thông tin cá nhân.
    assert "OD1002:" in system and "OD1001:" not in system and "OD1003:" not in system
    assert "0902002002" not in system and "Cau Giay" not in system
    assert [m["role"] for m in call["messages"][1:]] == ["user", "assistant", "user"]
    assert call["max_completion_tokens"] > 0
    assert "reasoning_effort" not in call


def test_openai_without_context_sends_no_history(client, monkeypatch):
    completions = FakeCompletions()
    use_fake_openai(monkeypatch, completions)
    first = send(client, "xin chào", mode="without_context")
    send(client, "lại là mình", mode="without_context", conversation_id=first["conversation_id"])
    assert [m["role"] for m in completions.calls[-1]["messages"]] == ["system", "user"]


def test_openai_failure_falls_back(client, monkeypatch):
    use_fake_openai(monkeypatch, FakeCompletions(error=OpenAIError("timeout")))
    body = send(client, "Chính sách đổi trả thế nào?")
    assert body["source"] == "fallback"
    assert "7 ngày" in body["reply"]


def test_empty_openai_answer_falls_back(client, monkeypatch):
    use_fake_openai(monkeypatch, FakeCompletions(reply="   "))
    assert send(client, "xin chào")["source"] == "fallback"


def test_reasoning_effort_is_forwarded(client, monkeypatch):
    monkeypatch.setenv("OPENAI_REASONING_EFFORT", "low")
    chat_service.get_settings.cache_clear()
    completions = FakeCompletions()
    use_fake_openai(monkeypatch, completions)
    send(client, "xin chào")
    assert completions.calls[-1]["reasoning_effort"] == "low"
