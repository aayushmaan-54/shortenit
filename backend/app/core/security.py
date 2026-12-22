import asyncio
import hashlib
import hmac
import secrets
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any, Literal, NewType
from uuid import uuid4

import jwt
from cryptography.fernet import Fernet
from fastapi import Cookie, Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt.exceptions import ExpiredSignatureError, InvalidTokenError
from pwdlib import PasswordHash
from pwdlib.exceptions import UnknownHashError

from app.utilities import CookieSpec

from .config import settings
from .exceptions import UnauthorizedException

# Configure hashing with recommended settings
hashing_context = PasswordHash.recommended()

# Initialize data encryption
fernet_cipher = Fernet(settings.encryption_key.encode("utf-8"))

# Bearer Auth token extractor; missing header handled below so it raises our exception
token_auth_scheme = HTTPBearer(auto_error=False)

# Constants
TOKEN_ISSUER = settings.token_issuer
TOKEN_AUDIENCES = {
    "access": settings.access_token_audience,
    "refresh": settings.refresh_token_audience,
}
TOKEN_TYPES = {"access": "at+jwt", "refresh": "rt+jwt"}
OTP_LENGTH = settings.otp_length
FINGERPRINT_COOKIE = CookieSpec(name="__Host-Fgp", path="/")
FINGERPRINT_BYTES = 32
OTP_COOKIE = CookieSpec(name="__Secure-Otp", path="/api/v1/auth")
OTP_COOKIE_BYTES = 32
SIGN_UP_TOKEN_BYTES = 32


# --------------- Hash ---------------
FastHash = NewType("FastHash", str)
KeyedHash = NewType("KeyedHash", str)


async def create_hardened_hash(entity: str):
    """Hash plaintext entity using Argon2id"""
    return await asyncio.to_thread(hashing_context.hash, entity)


async def verify_hardened_hash(entity: str, hashed_entity: str):
    """
    Verify plaintext entity against Argon2id hash;
    """
    try:
        return await asyncio.to_thread(hashing_context.verify, entity, hashed_entity)
    except UnknownHashError:
        return False


async def verify_and_update_hardened_hash(entity: str, hashed_entity: str):
    """
    Verify the hash and return an updated hash if cost parameters changed;
    """
    try:
        return await asyncio.to_thread(
            hashing_context.verify_and_update, entity, hashed_entity
        )
    except UnknownHashError:
        return False, None


def create_fast_hash(entity: str):
    """
    Generate deterministic SHA-256 hex digest;
    Only for high-entropy values
    """
    return FastHash(hashlib.sha256(entity.encode("utf-8")).hexdigest())


def verify_fast_hash(entity: str, hashed_entity: str):
    """Verify plaintext entity against a SHA-256 hash"""
    calculated_hash = create_fast_hash(entity=entity)
    return secrets.compare_digest(calculated_hash, hashed_entity)


def create_keyed_hash(entity: str):
    """
    Generate deterministic HMAC-SHA256 hex digest with a server secret
    """
    return KeyedHash(
        hmac.new(
            settings.hmac_secret_key.encode("utf-8"),
            entity.encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()
    )


def verify_keyed_hash(entity: str, hashed_entity: str):
    """Verify plaintext entity against an HMAC-SHA256 hash"""
    calculated_hash = create_keyed_hash(entity=entity)
    return secrets.compare_digest(calculated_hash, hashed_entity)


# --------------- OTP ---------------
def create_otp():
    """Generate cryptographically secure zero-padded numeric OTP"""
    return f"{secrets.randbelow(10**OTP_LENGTH):0{OTP_LENGTH}d}"


def create_otp_cookie():
    """Generate a random browser binding for OTP challenges"""
    return secrets.token_hex(OTP_COOKIE_BYTES)


def create_sign_up_token():
    """Generate a single-use token that authorizes finishing sign-up for a verified email"""
    return secrets.token_hex(SIGN_UP_TOKEN_BYTES)


# --------------- Fingerprint ---------------
def create_fingerprint():
    """Generate a random device fingerprint; raw value goes in the cookie"""
    return secrets.token_hex(FINGERPRINT_BYTES)


def verify_fingerprint(fingerprint: str | None, fingerprint_hash: str):
    """Verify the cookie fingerprint against the token's `fgp` claim"""
    if not fingerprint:
        return False
    return verify_fast_hash(fingerprint, fingerprint_hash)


# --------------- Encryption ---------------
def encrypt_entity(entity: str):
    """Two-Way Symmetric Encryption for secrets stored at rest"""
    return fernet_cipher.encrypt(entity.encode("utf-8")).decode("utf-8")


def decrypt_entity(entity: str):
    """Decrypt a Fernet ciphertext string back into plaintext"""
    return fernet_cipher.decrypt(entity.encode("utf-8")).decode("utf-8")


# --------------- Token ---------------
TokenType = Literal["access", "refresh"]


def _create_token(
    sub: str,
    token_type: TokenType,
    expires_in: int,
    fingerprint: str,
    session_id: str,
    session_expires_at: datetime,
    additional_claims: dict[str, Any] | None = None,
):
    """
    Create a signed JWT;
    `exp` never exceeds the session's absolute expiry, reserved claims override additional claims;
    """
    now = datetime.now(UTC)
    key_id, jwt_secret_key = next(reversed(settings.jwt_signing_keys.items()))

    payload = {
        **(additional_claims or {}),
        "sub": sub,
        "iat": now,
        "nbf": now,
        "exp": min(now + timedelta(seconds=expires_in), session_expires_at),
        "iss": TOKEN_ISSUER,
        "aud": TOKEN_AUDIENCES[token_type],
        "jti": str(uuid4()),
        "sid": session_id,
        "fgp": create_fast_hash(fingerprint),
    }

    headers = {
        "kid": key_id,
        "typ": TOKEN_TYPES[token_type],
    }

    return jwt.encode(
        payload=payload,
        key=jwt_secret_key,
        algorithm=settings.jwt_algorithm,
        headers=headers,
    )


def _decode_token(token: str, expected_type: TokenType, fingerprint: str | None):
    """
    Decode and validate a JWT, returning its payload;
    """
    header = jwt.get_unverified_header(token)

    if header.get("typ") != TOKEN_TYPES[expected_type]:
        raise InvalidTokenError("Invalid token type")

    kid = header.get("kid")
    jwt_secret_key = settings.jwt_signing_keys.get(kid) if kid else None

    if jwt_secret_key is None:
        raise InvalidTokenError("Invalid or missing Key ID (kid)")

    payload = jwt.decode(
        token,
        key=jwt_secret_key,
        algorithms=[settings.jwt_algorithm],
        audience=TOKEN_AUDIENCES[expected_type],
        issuer=TOKEN_ISSUER,
        leeway=settings.jwt_leeway_seconds,  # Clock skew allowance
        options={
            "require": [
                "exp",
                "iat",
                "sub",
                "jti",
                "iss",
                "aud",
                "nbf",
                "sid",
                "fgp",
            ]
        },
    )

    if not verify_fingerprint(fingerprint, payload["fgp"]):
        raise InvalidTokenError("Fingerprint mismatch")

    return payload


# --------------- Access Token ---------------
def create_access_token(
    sub: str,
    fingerprint: str,
    session_id: str,
    session_expires_at: datetime,
    additional_claims: dict[str, Any] | None = None,
):
    """Create a signed JWT Access token"""
    return _create_token(
        sub=sub,
        fingerprint=fingerprint,
        token_type="access",
        expires_in=settings.access_token_expires_in,
        session_id=session_id,
        session_expires_at=session_expires_at,
        additional_claims=additional_claims,
    )


def decode_access_token(access_token: str, fingerprint: str | None):
    """
    Decode and validate a JWT access token;
    returns the `sub` claim (user id);
    """
    return str(_decode_token(access_token, "access", fingerprint)["sub"])


# --------------- Refresh Token ---------------
def create_refresh_token(
    sub: str,
    fingerprint: str,
    session_id: str,
    session_expires_at: datetime,
    additional_claims: dict[str, Any] | None = None,
):
    """Create a signed JWT Refresh token"""
    return _create_token(
        sub=sub,
        token_type="refresh",
        expires_in=settings.refresh_token_expires_in,
        fingerprint=fingerprint,
        session_id=session_id,
        session_expires_at=session_expires_at,
        additional_claims=additional_claims,
    )


def decode_refresh_token(refresh_token: str, fingerprint: str | None):
    """
    Decode and validate a JWT refresh token;
    returns the full payload;
    """
    return _decode_token(refresh_token, "refresh", fingerprint)


# --------------- FastAPI Dependency ---------------
async def get_current_user_id(
    credentials: Annotated[
        HTTPAuthorizationCredentials | None, Depends(token_auth_scheme)
    ],
    fingerprint: Annotated[str | None, Cookie(alias=FINGERPRINT_COOKIE.name)] = None,
):
    """
    FastAPI route dependency to parse Bearer authorization header;
    the fingerprint cookie must match the token's `fgp` claim
    """
    if credentials is None:
        raise UnauthorizedException("Not authenticated")

    try:
        return decode_access_token(credentials.credentials, fingerprint)

    except ExpiredSignatureError:
        raise UnauthorizedException("Token has expired") from None

    except InvalidTokenError:
        raise UnauthorizedException("Could not validate credentials") from None
