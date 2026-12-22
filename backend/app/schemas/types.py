from typing import Annotated, Any

from bson import ObjectId
from pydantic import BeforeValidator, EmailStr, GetJsonSchemaHandler, StringConstraints
from pydantic_core import core_schema


def _normalize_email(value: Any):
    return value.strip().lower() if isinstance(value, str) else value


Email = Annotated[EmailStr, BeforeValidator(_normalize_email)]

# Opts out of `RequestModel`'s whitespace stripping; a password must be kept exactly as typed
Password = Annotated[
    str, StringConstraints(strip_whitespace=False, min_length=8, max_length=64)
]


class PyObjectId(ObjectId):
    """
    Custom BSON ObjectId type for Pydantic models, providing ObjectId validation,
    string serialization, and JSON Schema support.
    """

    @classmethod
    def __get_pydantic_core_schema__(cls, _source_type: Any, _handler: Any):
        """Called by pydantic on validation & serialization"""

        def validate(value: str | ObjectId):
            if not ObjectId.is_valid(value):
                raise ValueError("Invalid ObjectId")
            return ObjectId(value)

        return core_schema.no_info_plain_validator_function(
            function=validate, serialization=core_schema.to_string_ser_schema()
        )

    @classmethod
    def __get_pydantic_json_schema__(
        cls, _core_schema: core_schema.CoreSchema, handler: GetJsonSchemaHandler
    ):
        """Called by pydantic to generate JSON Schema for OpenAPI docs"""
        return handler(core_schema.str_schema())
