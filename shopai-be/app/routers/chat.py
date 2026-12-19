from fastapi import APIRouter, Request

from app.config import get_settings
from app.rate_limit import RateLimiter, client_ip
from app.schemas.chat import ChatRequest, ChatResponse
from app.services.chat_service import handle_chat

router = APIRouter(prefix="/api/chat", tags=["chat"])

limiter = RateLimiter(get_settings().chat_rate_limit_per_minute)


@router.post("", response_model=ChatResponse)
def chat(payload: ChatRequest, request: Request):
    limiter.check(client_ip(request), "Bạn gửi tin nhắn hơi nhanh, đợi một chút rồi thử lại nhé.")
    return handle_chat(payload)
