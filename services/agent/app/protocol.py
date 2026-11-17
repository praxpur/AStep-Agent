from typing import Any, Literal
from pydantic import BaseModel, ConfigDict, Field
PROTOCOL_VERSION = 1
MAX_LINE = 2 * 1024 * 1024
class Request(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    v: Literal[1]
    id: str = Field(min_length=1, max_length=128, pattern=r"^[a-zA-Z0-9_-]+$")
    method: str = Field(max_length=64)
    params: dict[str, Any] = Field(default_factory=dict)
class Fault(Exception):
    def __init__(self, code, message, details=None):
        self.code, self.message, self.details = code, message, details or {}
        super().__init__(message)
