import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class OrderItemCreate(BaseModel):
    product_id: uuid.UUID
    product_name: str = Field(min_length=2, max_length=255)
    quantity: int = Field(default=1, ge=1)
    unit_price: Decimal = Field(gt=0)


class OrderItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    product_id: uuid.UUID
    product_name: str
    quantity: int
    unit_price: Decimal


class OrderCreate(BaseModel):
    customer: "CustomerCreate"
    items: list[OrderItemCreate] = Field(min_length=1)
    source: str = Field(default="api", max_length=64)


class OrderResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    customer_id: uuid.UUID
    status: str
    total_amount: Decimal
    currency: str
    source: str
    created_at: datetime
    items: list[OrderItemResponse] = []


class CustomerCreate(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=255)


class CustomerResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: EmailStr
    full_name: str
    created_at: datetime


class OrderStatusUpdate(BaseModel):
    status: str
