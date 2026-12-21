from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from config import MAX_MESSAGE_LENGTH


class WSMessage(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["transcript", "confirm", "cancel"]
    text: str | None = Field(default=None, max_length=MAX_MESSAGE_LENGTH)
    id: str | None = Field(default=None, max_length=64)
