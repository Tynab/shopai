from fastapi import APIRouter, HTTPException, Request

from app.config import get_settings
from app.rate_limit import RateLimiter
from app.schemas.chat import ChatRequest, ChatResponse
from app.services.chat_service import handle_chat

router = APIRouter(prefix="/api/chat", tags=["chat"])

limiter = RateLimiter(get_settings().chat_rate_limit_per_minute)


@router.post("", response_model=ChatResponse)
def chat(payload: ChatRequest, request: Request):
    key = request.client.host if request.client else "unknown"
    if not limiter.allow(key):
        raise HTTPException(
            status_code=429,
            detail="Bạn gửi tin nhắn hơi nhanh, đợi một chút rồi thử lại nhé.",
            headers={"Retry-After": str(limiter.retry_after(key))},
        )
    return handle_chat(payload)
