from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Cookie, Response, status

from app.api.v1.auth.schema import (
    CompleteSignUpRequest,
    ConfirmUserRequest,
    ConfirmUserResponse,
    ResendConfirmationEmailRequest,
    SignUpRequest,
)
from app.api.v1.auth.service import AuthService
from app.core import OTP_COOKIE, create_otp_cookie, settings
from app.schemas.response import ApiResponse
from app.utilities import clear_secure_cookie, set_secure_cookie

# Prefix: /api/v1/auth/
router = APIRouter()


@router.post(
    "/sign-up",
    response_model=ApiResponse[None],
)
async def sign_up(
    user_data: SignUpRequest,
    response: Response,
    background_tasks: BackgroundTasks,
    otp_cookie: Annotated[str | None, Cookie(alias=OTP_COOKIE.name)] = None,
):
    """Start Sign Up"""
    otp_cookie = otp_cookie or create_otp_cookie()

    result = await AuthService().sign_up(
        email=user_data.email,
        otp_cookie=otp_cookie,
        background_tasks=background_tasks,
    )

    set_secure_cookie(response, OTP_COOKIE, otp_cookie, settings.otp_expires_in)

    return ApiResponse(message=result["message"])


@router.post("/user/confirm/resend", response_model=ApiResponse[None])
async def resend_confirmation_email(
    payload: ResendConfirmationEmailRequest,
    response: Response,
    background_tasks: BackgroundTasks,
    otp_cookie: Annotated[str | None, Cookie(alias=OTP_COOKIE.name)] = None,
):
    """Resend Confirmation Email"""
    otp_cookie = otp_cookie or create_otp_cookie()

    # Same flow as starting sign-up;
    result = await AuthService().sign_up(
        email=payload.email, otp_cookie=otp_cookie, background_tasks=background_tasks
    )

    set_secure_cookie(response, OTP_COOKIE, otp_cookie, settings.otp_expires_in)

    return ApiResponse(message=result["message"])


@router.post("/user/confirm", response_model=ApiResponse[ConfirmUserResponse])
async def confirm_user(
    payload: ConfirmUserRequest,
    response: Response,
    otp_cookie: Annotated[str | None, Cookie(alias=OTP_COOKIE.name)] = None,
):
    """Confirm User"""
    result = await AuthService().confirm_user(
        email=payload.email, otp=payload.otp, otp_cookie=otp_cookie
    )

    clear_secure_cookie(response, OTP_COOKIE)

    return ApiResponse(
        message="Email verified successfully",
        data=ConfirmUserResponse(sign_up_token=result["sign_up_token"]),
    )


@router.post(
    "/sign-up/complete",
    response_model=ApiResponse[None],
    status_code=status.HTTP_201_CREATED,
)
async def complete_sign_up(payload: CompleteSignUpRequest):
    """Complete Sign Up"""
    await AuthService().complete_sign_up(
        sign_up_token=payload.sign_up_token,
        username=payload.username,
        password=payload.password,
    )

    return ApiResponse(message="Account created successfully")


@router.post("/login")
async def login():
    """Login"""
    pass


@router.post("/refresh")
async def refresh_token():
    """Refresh Access Token"""
    pass


@router.get("/me")
async def get_me():
    """Get Current User"""
    pass


@router.post("/logout")
async def logout():
    """Logout"""
    pass


@router.get("/sessions")
async def get_sessions():
    """Get all sessions"""
    pass


@router.delete("/sessions/{session_id}")
async def delete_session(session_id: str):
    """Delete a session"""
    pass


@router.delete("/sessions")
async def delete_all_sessions():
    """Delete all sessions"""
    pass


@router.post("/change-password")
async def change_password():
    """Change Password"""
    pass


@router.post("/forgot-password")
async def forgot_password():
    """Forgot Password"""
    pass


@router.post("/forgot-password/verify")
async def verify_forgot_password():
    """Verify Forgot Password"""
    pass


@router.post("/reset-password")
async def reset_password():
    """Reset Password"""
    pass


@router.get("/google/login")
async def google_login():
    """Redirect to Google Login"""
    pass


@router.get("/google/callback")
async def google_callback():
    """Handle Google Login Callback"""
    pass
