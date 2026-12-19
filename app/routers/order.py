from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, status

from app.dependencies import CurrentUserDep, ShowtimeServiceDep
from app.exceptions import OrderNotFound
from app.models.order import Order
from app.schemas.order import FullOrderRead, OrderRead

router = APIRouter(prefix="/orders", tags=["Order"])


@router.get("", response_model=list[OrderRead], status_code=status.HTTP_200_OK)
async def get_orders(
    user: CurrentUserDep,
    service: ShowtimeServiceDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[Order]:
    return await service.get_orders(user.id, limit, offset)


@router.get("/{order_id}", response_model=FullOrderRead, status_code=status.HTTP_200_OK)
async def get_order_by_id(
    user: CurrentUserDep, service: ShowtimeServiceDep, order_id: UUID
) -> FullOrderRead:
    try:
        order = await service.get_order_by_id(user_id=user.id, order_id=order_id)
    except OrderNotFound as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Order not found"
        ) from exc

    return order
