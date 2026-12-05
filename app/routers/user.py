from fastapi import APIRouter, HTTPException, status

from app.dependencies import UserServiceDep
from app.schemas.user import UserCreate, UserRead
from app.services.user import UserAlreadyExists

router = APIRouter(prefix="/users", tags=["User"])


@router.post("", status_code=status.HTTP_201_CREATED, response_model=UserRead)
async def register(user_service: UserServiceDep, data: UserCreate):
    try:
        return await user_service.create_user(data)
    except UserAlreadyExists as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="Email ou username is already taken"
        ) from exc
