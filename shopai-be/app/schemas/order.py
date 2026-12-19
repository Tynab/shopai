import re
from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints, field_validator

PHONE_PATTERN = r"^(\+84|0)\d{9,10}$"

CleanStr = Annotated[str, StringConstraints(strip_whitespace=True)]


class CartItemInput(BaseModel):
    product_id: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64)]
    quantity: int = Field(ge=1, le=99)


class CreateOrderRequest(BaseModel):
    customer_name: Annotated[CleanStr, StringConstraints(min_length=2, max_length=100)]
    phone: Annotated[CleanStr, StringConstraints(max_length=20)]
    address: Annotated[CleanStr, StringConstraints(min_length=8, max_length=300)]
    items: list[CartItemInput] = Field(min_length=1, max_length=50)

    @field_validator("phone", mode="before")
    @classmethod
    def normalize_phone(cls, value: object) -> object:
        if isinstance(value, str):
            return "".join(char for char in value if char.isdigit() or char == "+")
        return value

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, value: str) -> str:
        if not re.fullmatch(PHONE_PATTERN, value):
            raise ValueError("Số điện thoại không hợp lệ (ví dụ 0901234567)")
        return value


class OrderItem(BaseModel):
    product_id: str
    product_name: str
    quantity: int
    price: int


class Order(BaseModel):
    id: str
    customer_name: str
    phone: str
    address: str
    status: str
    total_amount: int
    items: list[OrderItem]
    created_at: str
