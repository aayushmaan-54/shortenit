from typing import NamedTuple

from fastapi import Response

SECURE_COOKIE_FLAGS = {
    "secure": True,
    "httponly": True,
    "samesite": "strict",
}


class CookieSpec(NamedTuple):
    """A cookie's name and path; deleting must use the same path it was set with"""

    name: str
    path: str


def set_secure_cookie(response: Response, cookie: CookieSpec, value: str, max_age: int):
    """Set a cookie with the shared security flags"""
    response.set_cookie(
        key=cookie.name,
        value=value,
        max_age=max_age,
        path=cookie.path,
        **SECURE_COOKIE_FLAGS,
    )


def clear_secure_cookie(response: Response, cookie: CookieSpec):
    """Remove a cookie set by `set_secure_cookie`"""
    response.delete_cookie(key=cookie.name, path=cookie.path, **SECURE_COOKIE_FLAGS)
