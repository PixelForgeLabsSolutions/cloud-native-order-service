import uuid
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.logging import get_logger
from app.core.metrics import (
    CACHE_HIT_TOTAL,
    CACHE_MISS_TOTAL,
    ORDERS_TOTAL,
    observe_order_create,
)
from app.core.redis import redis_client
from app.models.order import Customer, Order, OrderItem, OrderStatus
from app.schemas.order import OrderCreate, OrderStatusUpdate

logger = get_logger(__name__)

ORDER_CACHE_TTL = 300  # 5 minutes
ORDER_CACHE_PREFIX = "order:"


class OrderService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def _get_or_create_customer(self, email: str, full_name: str) -> Customer:
        result = await self.db.execute(select(Customer).where(Customer.email == email))
        customer = result.scalar_one_or_none()
        if customer is None:
            customer = Customer(email=email, full_name=full_name)
            self.db.add(customer)
            await self.db.flush()
            logger.info("customer_created", email=email)
        return customer

    @observe_order_create
    async def create_order(self, payload: OrderCreate) -> Order:
        customer = await self._get_or_create_customer(
            payload.customer.email, payload.customer.full_name
        )

        total = sum(
            (item.unit_price * item.quantity for item in payload.items),
            start=Decimal("0.00"),
        )
        order = Order(
            customer_id=customer.id,
            total_amount=total,
            currency="RUB",
            source=payload.source,
        )
        for item in payload.items:
            order.items.append(
                OrderItem(
                    product_id=item.product_id,
                    product_name=item.product_name,
                    quantity=item.quantity,
                    unit_price=item.unit_price,
                )
            )

        self.db.add(order)
        await self.db.commit()
        await self.db.refresh(order, attribute_names=["id"])

        await self._cache_delete(order.id)
        ORDERS_TOTAL.labels(source=payload.source).inc()
        logger.info(
            "order_created",
            order_id=str(order.id),
            customer_id=str(customer.id),
            total=str(total),
        )
        return order

    async def _cache_delete(self, order_id: uuid.UUID) -> None:
        try:
            await redis_client.delete(f"{ORDER_CACHE_PREFIX}{order_id}")
        except Exception:
            logger.warning("cache_delete_failed", order_id=str(order_id))

    async def _cache_get_order(self, order_id: uuid.UUID) -> Any | None:
        try:
            return await redis_client.get(f"{ORDER_CACHE_PREFIX}{order_id}")
        except Exception:
            logger.warning("cache_get_failed", order_id=str(order_id))
            return None

    async def _cache_set_order(self, order_id: uuid.UUID) -> None:
        try:
            await redis_client.set(
                f"{ORDER_CACHE_PREFIX}{order_id}", str(order_id), ex=ORDER_CACHE_TTL
            )
        except Exception:
            logger.warning("cache_set_failed", order_id=str(order_id))

    async def get_order(self, order_id: uuid.UUID) -> Order | None:
        cached = await self._cache_get_order(order_id)
        if cached:
            CACHE_HIT_TOTAL.labels(cache="orders").inc()
            logger.info("order_cache_hit", order_id=str(order_id))
        else:
            CACHE_MISS_TOTAL.labels(cache="orders").inc()

        result = await self.db.execute(
            select(Order)
            .where(Order.id == order_id)
            .options(selectinload(Order.items), selectinload(Order.customer))
        )
        order = result.scalar_one_or_none()
        if order is not None:
            await self._cache_set_order(order.id)
        return order

    async def update_order_status(
        self, order_id: uuid.UUID, update: OrderStatusUpdate
    ) -> Order | None:
        try:
            new_status = OrderStatus(update.status)
        except ValueError as exc:
            raise ValueError(f"invalid status: {update.status}") from exc

        result = await self.db.execute(
            select(Order)
            .where(Order.id == order_id)
            .with_for_update()
            .options(selectinload(Order.items), selectinload(Order.customer))
        )
        order = result.scalar_one_or_none()
        if order is None:
            return None

        old_status = order.status
        order.status = new_status
        await self.db.commit()
        await self.db.refresh(order, attribute_names=["id"])

        await self._cache_delete(order_id)
        logger.info(
            "order_status_changed",
            order_id=str(order_id),
            old=old_status.value,
            new=new_status.value,
        )
        return order

    async def list_orders(
        self, status: OrderStatus | None = None, limit: int = 50, offset: int = 0
    ) -> list[Order]:
        query = select(Order).options(selectinload(Order.items), selectinload(Order.customer))
        if status is not None:
            query = query.where(Order.status == status)
        query = query.order_by(Order.created_at.desc()).limit(limit).offset(offset)
        result = await self.db.execute(query)
        return list(result.scalars().all())
