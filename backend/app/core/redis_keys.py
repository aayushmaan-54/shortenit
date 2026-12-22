from typing import Literal

from .security import FastHash, KeyedHash

REDIS_KEY_PREFIX = "shortenit"
AUTH_KEY_PREFIX = f"{REDIS_KEY_PREFIX}:auth"

OtpPurpose = Literal["verify_email", "reset_password"]


class RedisKey:
    """Single source of Redis key names"""

    # --------------- OTP ---------------
    @staticmethod
    def otp(purpose: OtpPurpose, email_hash: KeyedHash, otp_cookie_hash: FastHash):
        return f"{AUTH_KEY_PREFIX}:otp:{purpose}:{email_hash}:{otp_cookie_hash}"

    @staticmethod
    def otp_cooldown(
        purpose: OtpPurpose, email_hash: KeyedHash, otp_cookie_hash: FastHash
    ):
        return (
            f"{AUTH_KEY_PREFIX}:otp_cooldown:{purpose}:{email_hash}:{otp_cookie_hash}"
        )

    # --------------- Sign-up ---------------
    @staticmethod
    def sign_up(token_hash: FastHash):
        return f"{AUTH_KEY_PREFIX}:sign_up:{token_hash}"
