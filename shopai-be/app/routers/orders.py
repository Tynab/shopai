from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, status

from app.schemas.order import CreateOrderRequest, Order
from app.services import data_service

router = APIRouter(prefix="/api/orders", tags=["orders"])


def _digits(value: str) -> str:
    digits = "".join(char for char in value if char.isdigit())
    # +84901234567 và 0901234567 là cùng một số.
    return "0" + digits[2:] if value.strip().startswith("+84") else digits


def mask_phone(phone: str) -> str:
    digits = _digits(phone)
    if len(digits) < 7:
        return "*" * len(digits)
    return f"{digits[:3]}{'*' * (len(digits) - 6)}{digits[-3:]}"


def mask_address(address: str) -> str:
    # Chỉ giữ phần tỉnh/thành (sau dấu phẩy cuối cùng).
    parts = [part.strip() for part in address.split(",") if part.strip()]
    return f"***, {parts[-1]}" if len(parts) > 1 else "***"


def mask_name(name: str) -> str:
    words = name.split()
    if len(words) <= 1:
        return f"{name[:1]}***"
    return " ".join([*(f"{word[0]}." for word in words[:-1]), words[-1]])


@router.get("/{order_id}", response_model=Order)
def retrieve_order(
    order_id: str,
    phone: Annotated[
        str | None, Query(max_length=20, description="Số điện thoại đặt hàng để xem đầy đủ thông tin")
    ] = None,
):
    order = data_service.get_order(order_id)
    if not order:
        raise HTTPException(status_code=404, detail="Không tìm thấy đơn hàng")
    # Mã đơn tăng dần nên dễ đoán: ai không có số điện thoại đặt hàng chỉ thấy thông tin đã che.
    if not phone or _digits(phone) != _digits(order["phone"]):
        order = {
            **order,
            "customer_name": mask_name(order["customer_name"]),
            "phone": mask_phone(order["phone"]),
            "address": mask_address(order["address"]),
        }
    return order


@router.post("", response_model=Order, status_code=status.HTTP_201_CREATED)
def create_order(payload: CreateOrderRequest):
    try:
        return data_service.create_order(payload)
    except data_service.ProductNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except data_service.OutOfStockError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
