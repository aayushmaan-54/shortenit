from pydantic import BaseModel, Field

from app.schemas import Email, Password, RequestModel


class SignUpRequest(RequestModel):
    """SignUp Request Model"""

    email: Email


class ConfirmUserRequest(RequestModel):
    """Confirm User Request Model"""

    email: Email
    otp: str = Field(
        ...,
        pattern=r"^\d{6}$",
        description="6-digit One Time Password (OTP) sent to the user's email.",
    )


class ConfirmUserResponse(BaseModel):
    """Confirm User Response Model"""

    sign_up_token: str


class CompleteSignUpRequest(RequestModel):
    """Complete Sign Up Request Model"""

    sign_up_token: str
    username: str = Field(
        ...,
        min_length=3,
        max_length=30,
        pattern=r"^[a-zA-Z0-9_.]+$",
        description="Only alphanumeric characters, underscores & . allowed.",
    )
    password: Password = Field(..., description="Must be between 8 and 64 characters.")


class ResendConfirmationEmailRequest(RequestModel):
    """Resend Confirmation Email Request Model"""

    email: Email
