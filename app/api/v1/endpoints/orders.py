import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db_session
from app.models.order import OrderStatus
from app.schemas.order import OrderCreate, OrderResponse, OrderStatusUpdate
from app.services.order_service import OrderService

router = APIRouter(prefix="/orders", tags=["orders"])

DbDep = Annotated[AsyncSession, Depends(get_db_session)]


def _order_to_response(order) -> OrderResponse:
    return OrderResponse(
        id=order.id,
        customer_id=order.customer_id,
        status=order.status.value,
        total_amount=order.total_amount,
        currency=order.currency,
        source=order.source,
        created_at=order.created_at,
        items=order.items,
    )


@router.post(
    "/",
    response_model=OrderResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create an order",
)
async def create_order(payload: OrderCreate, db: DbDep) -> OrderResponse:
    service = OrderService(db)
    order = await service.create_order(payload)
    return _order_to_response(order)


@router.get(
    "/{order_id}",
    response_model=OrderResponse,
    summary="Get an order by ID",
)
async def get_order(order_id: uuid.UUID, db: DbDep) -> OrderResponse:
    service = OrderService(db)
    order = await service.get_order(order_id)
    if order is None:
        raise HTTPException(status_code=404, detail="order not found")
    return _order_to_response(order)


@router.patch(
    "/{order_id}",
    response_model=OrderResponse,
    summary="Update order status",
)
async def update_order_status(
    order_id: uuid.UUID, update: OrderStatusUpdate, db: DbDep
) -> OrderResponse:
    service = OrderService(db)
    try:
        order = await service.update_order_status(order_id, update)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if order is None:
        raise HTTPException(status_code=404, detail="order not found")
    return _order_to_response(order)


@router.get(
    "/",
    response_model=list[OrderResponse],
    summary="List orders",
)
async def list_orders(
    db: DbDep,
    status_filter: Annotated[OrderStatus | None, Query(alias="status")] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[OrderResponse]:
    service = OrderService(db)
    orders = await service.list_orders(status_filter, limit=limit, offset=offset)
    return [_order_to_response(order) for order in orders]
