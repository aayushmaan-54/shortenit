from typing import Any, cast

from fastapi import BackgroundTasks
from pymongo.errors import DuplicateKeyError

from app.api.v1.auth.repository import UserRepository
from app.clients import redis_client
from app.clients.aws import send_email
from app.core import settings
from app.core.exceptions import BadRequestException, ConflictException
from app.core.redis_keys import OtpPurpose, RedisKey
from app.core.security import (
    FastHash,
    KeyedHash,
    create_fast_hash,
    create_hardened_hash,
    create_keyed_hash,
    create_otp,
    create_sign_up_token,
    decrypt_entity,
    encrypt_entity,
    verify_keyed_hash,
)
from app.core.templates import email_templates

SIGN_UP_MESSAGE = "Check your email for instructions to continue"
EXPIRED_OTP_MESSAGE = "Invalid or expired code. Please request a new one"
EXPIRED_SIGN_UP_MESSAGE = "Your sign-up session has expired. Please start again"

# Mapping of OTP purposes to email templates and subjects
OTP_EMAILS = {
    "verify_email": ("verify_email", f"Your {settings.app_name} verification code"),
}


class AuthService:
    def _send_email(
        self,
        template_name: str,
        subject: str,
        email: str,
        context: dict[str, Any],
        background_tasks: BackgroundTasks,
    ):
        """Render the HTML and text versions of an email template and send it in the background"""
        html_body = email_templates.get_template(f"{template_name}.html").render(
            context
        )
        text_body = email_templates.get_template(f"{template_name}.txt").render(context)

        background_tasks.add_task(
            send_email,
            to_email=[email],
            subject=subject,
            html_body=html_body,
            text_body=text_body,
        )

    def _send_account_exists_email(self, email: str, background_tasks: BackgroundTasks):
        """Tell the owner of a registered email that someone tried to sign up with it"""
        self._send_email(
            template_name="account_exists",
            subject=f"Sign-up attempt on your {settings.app_name} account",
            email=email,
            context={
                "app_name": settings.app_name,
                "login_url": f"{settings.frontend_origin}/login",
            },
            background_tasks=background_tasks,
        )

    async def _send_otp(
        self,
        purpose: OtpPurpose,
        email: str,
        email_hash: KeyedHash,
        otp_cookie_hash: FastHash,
        background_tasks: BackgroundTasks,
    ):
        """
        Generate an OTP; Set its keyed hash in Redis; Send it in email
        """
        otp = create_otp()

        await redis_client.set(
            RedisKey.otp(purpose, email_hash, otp_cookie_hash),
            create_keyed_hash(otp),
            ex=settings.otp_expires_in,
        )

        template_name, subject = OTP_EMAILS[purpose]
        self._send_email(
            template_name=template_name,
            subject=subject,
            email=email,
            context={
                "app_name": settings.app_name,
                "otp_code": otp,
                "otp_expires_in": settings.otp_expires_in // 60,
            },
            background_tasks=background_tasks,
        )

    async def sign_up(
        self,
        email: str,
        otp_cookie: str,
        background_tasks: BackgroundTasks,
    ):
        """
        Start sign-up by sending an email verification OTP;
        a registered email gets an account-exists notice instead;
        """
        email_hash = create_keyed_hash(email)
        otp_cookie_hash = create_fast_hash(otp_cookie)

        if await UserRepository().exists_by_email(email):
            self._send_account_exists_email(email, background_tasks)
            return {"message": SIGN_UP_MESSAGE}

        await self._send_otp(
            purpose="verify_email",
            email=email,
            email_hash=email_hash,
            otp_cookie_hash=otp_cookie_hash,
            background_tasks=background_tasks,
        )

        return {"message": SIGN_UP_MESSAGE}

    async def confirm_user(self, email: str, otp: str, otp_cookie: str | None):
        """
        Verify the email OTP for this browser and issue a single-use sign-up token;
        the user is created only when sign-up is completed with that token;
        """
        if not otp_cookie:
            raise BadRequestException(EXPIRED_OTP_MESSAGE)

        otp_key = RedisKey.otp(
            "verify_email", create_keyed_hash(email), create_fast_hash(otp_cookie)
        )
        stored_otp_hash = cast(str | None, await redis_client.get(otp_key))

        if stored_otp_hash is None:
            raise BadRequestException(EXPIRED_OTP_MESSAGE)

        if not verify_keyed_hash(otp, stored_otp_hash):
            raise BadRequestException("Invalid code")

        if not await redis_client.delete(otp_key):
            raise BadRequestException(EXPIRED_OTP_MESSAGE)

        sign_up_token = create_sign_up_token()
        await redis_client.set(
            RedisKey.sign_up(create_fast_hash(sign_up_token)),
            encrypt_entity(email),
            ex=settings.sign_up_token_expires_in,
        )

        return {"sign_up_token": sign_up_token}

    async def complete_sign_up(self, sign_up_token: str, username: str, password: str):
        """
        Create the user for the email verified by the sign-up token;
        the token is consumed only on success, so a taken username can be retried;
        """
        sign_up_key = RedisKey.sign_up(create_fast_hash(sign_up_token))
        encrypted_email = cast(str | None, await redis_client.get(sign_up_key))

        if encrypted_email is None:
            raise BadRequestException(EXPIRED_SIGN_UP_MESSAGE)

        email = decrypt_entity(encrypted_email)
        password_hash = await create_hardened_hash(password)

        try:
            user_id = await UserRepository().create_user(
                username=username, email=email, password_hash=password_hash
            )
        except DuplicateKeyError as exc:
            duplicate_field = next(iter((exc.details or {}).get("keyPattern", {})), "")

            if duplicate_field == "username":
                raise ConflictException("Username is already taken") from None

            if duplicate_field != "email":
                raise

            await redis_client.delete(sign_up_key)
            raise BadRequestException(EXPIRED_SIGN_UP_MESSAGE) from None

        await redis_client.delete(sign_up_key)

        return {"user_id": user_id}
