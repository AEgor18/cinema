from fastapi import APIRouter, HTTPException, status

from app.dependencies import CurrentUserDep, EmailConfirmationServiceDep, UserServiceDep
from app.exceptions import ConfirmReject, UserAlreadyExists
from app.models.user import User
from app.schemas.token import ConfirmEmail
from app.schemas.user import UserCreate, UserRead

router = APIRouter(prefix="/users", tags=["User"])


@router.post("", status_code=status.HTTP_201_CREATED, response_model=UserRead)
async def register(user_service: UserServiceDep, data: UserCreate) -> User:
    try:
        return await user_service.create_user(data)
    except UserAlreadyExists as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="Email ou username is already taken"
        ) from exc


@router.post("/verify-email", status_code=status.HTTP_204_NO_CONTENT)
async def confirm_email(
    email_confirm_service: EmailConfirmationServiceDep, data: ConfirmEmail
) -> None:
    try:
        await email_confirm_service.confirm(data.token)
    except ConfirmReject as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid token"
        ) from exc


@router.get("/me", response_model=UserRead, status_code=status.HTTP_200_OK)
async def get_me(current_user: CurrentUserDep) -> User:
    return current_user
