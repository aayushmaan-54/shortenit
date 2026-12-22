from .config import settings
from .exception_handlers import (
    app_exception_handler,
    build_error_response,
    exception_handlers,
)
from .exceptions import (
    AppException,
    BadRequestException,
    ConflictException,
    ForbiddenException,
    NotFoundException,
    PayloadTooLargeException,
    TooManyRequestsException,
    UnauthorizedException,
)
from .logger import logger
from .redis_keys import OtpPurpose, RedisKey
from .security import (
    FINGERPRINT_COOKIE,
    OTP_COOKIE,
    FastHash,
    KeyedHash,
    create_access_token,
    create_fast_hash,
    create_fingerprint,
    create_hardened_hash,
    create_otp_cookie,
    create_sign_up_token,
    create_refresh_token,
    decode_access_token,
    decode_refresh_token,
    decrypt_entity,
    encrypt_entity,
    get_current_user_id,
    verify_and_update_hardened_hash,
    verify_fast_hash,
    verify_fingerprint,
    verify_hardened_hash,
)
from .templates import email_templates

# `lifespan` is not re-exported: it imports `app.clients`, which imports `app.core` (circular)
