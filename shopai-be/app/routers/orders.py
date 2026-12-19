from typing import Annotated

from fastapi import APIRouter, Header, HTTPException, Request, Response, status

from app.config import get_settings
from app.rate_limit import RateLimiter, client_ip
from app.schemas.order import CreateOrderRequest, Order, OrderLookupRequest, OrderSummary
from app.services import data_service

router = APIRouter(prefix="/api/orders", tags=["orders"])

_settings = get_settings()
create_limiter = RateLimiter(_settings.order_rate_limit_per_hour, window_seconds=3600)
lookup_limiter = RateLimiter(_settings.order_lookup_rate_limit_per_minute)

NOT_FOUND = "Không tìm thấy đơn hàng"
IdempotencyKey = Annotated[
    str | None,
    Header(
        alias="Idempotency-Key",
        min_length=8,
        max_length=100,
        description="Mã ngẫu nhiên cho mỗi lần đặt; gửi lại cùng mã sẽ nhận lại đơn cũ thay vì tạo đơn mới",
    ),
]


@router.get("/{order_id}", response_model=OrderSummary)
def retrieve_order(order_id: str, request: Request):
    """Trạng thái và sản phẩm của đơn. Không trả tên, số điện thoại, địa chỉ: xem đầy đủ qua POST /lookup."""
    lookup_limiter.check(client_ip(request), "Bạn tra đơn hơi nhanh, thử lại sau ít phút nhé.")
    order = data_service.get_order(order_id)
    if not order:
        raise HTTPException(status_code=404, detail=NOT_FOUND)
    return order


@router.post("/lookup", response_model=Order)
def lookup_order(payload: OrderLookupRequest, request: Request):
    """Đơn đầy đủ khi số điện thoại khớp. Sai mã hay sai số đều trả 404 giống nhau."""
    lookup_limiter.check(client_ip(request), "Bạn tra đơn hơi nhanh, thử lại sau ít phút nhé.")
    order = data_service.find_order_for_customer(payload.order_id, payload.phone)
    if not order:
        raise HTTPException(status_code=404, detail=NOT_FOUND)
    return order


@router.post("", response_model=Order, status_code=status.HTTP_201_CREATED)
def create_order(
    payload: CreateOrderRequest,
    request: Request,
    response: Response,
    idempotency_key: IdempotencyKey = None,
):
    message = "Bạn đặt hàng hơi nhiều trong thời gian ngắn, thử lại sau nhé."
    create_limiter.check(f"ip:{client_ip(request)}", message)
    create_limiter.check(f"phone:{payload.phone}", message)
    try:
        order, created = data_service.create_order(payload, idempotency_key)
    except data_service.ProductNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except (data_service.OutOfStockError, data_service.IdempotencyConflictError) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if not created:
        response.status_code = status.HTTP_200_OK
    return order
