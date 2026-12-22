from pydantic import BaseModel, ConfigDict


class RequestModel(BaseModel):
    """Base for request bodies; rejects unknown fields and strips whitespace from strings"""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
