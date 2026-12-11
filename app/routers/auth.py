from collections.abc import Callable, Coroutine
from typing import Any

from fastapi import APIRouter, HTTPException, Request, Response, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute

from app.dependencies import AuthSessionServiceDep
from app.exceptions import InvalidCredentials
from app.schemas.token import GrantTokens, RefreshToken
from app.schemas.user import LoginRequest


class AuthRoute(APIRoute):
    def get_route_handler(self) -> Callable[[Request], Coroutine[Any, Any, Response]]:
        handle_request = super().get_route_handler()

        async def handle_auth_request(request: Request) -> Response:
            try:
                return await handle_request(request)
            except RequestValidationError as exc:
                detail = [
                    {"loc": error["loc"], "msg": error["msg"], "type": error["type"]}
                    for error in exc.errors()
                ]

                return JSONResponse(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, content={"detail": detail}
                )

        return handle_auth_request


router = APIRouter(prefix="/auth", tags=["Auth"], route_class=AuthRoute)


@router.post("/login", response_model=GrantTokens, status_code=status.HTTP_200_OK)
async def login(auth_session_service: AuthSessionServiceDep, data: LoginRequest) -> GrantTokens:
    try:
        return await auth_session_service.login(data)
    except InvalidCredentials as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials"
        ) from exc


@router.post("/refresh", response_model=GrantTokens, status_code=status.HTTP_200_OK)
async def refresh(
    auth_session_service: AuthSessionServiceDep, data: RefreshToken
) -> GrantTokens | JSONResponse:
    try:
        result = await auth_session_service.refresh(data.refresh_token.get_secret_value())
    except InvalidCredentials as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials"
        ) from exc

    if result is None:
        return JSONResponse(
            status_code=status.HTTP_401_UNAUTHORIZED, content={"detail": "Invalid credentials"}
        )

    return result


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(auth_session_service: AuthSessionServiceDep, data: RefreshToken) -> None:
    await auth_session_service.logout(data.refresh_token.get_secret_value())
