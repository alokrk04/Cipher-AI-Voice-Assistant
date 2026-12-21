from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from config import MAX_MESSAGE_LENGTH


class WSMessage(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["transcript", "confirm", "voice_confirm", "cancel", "task_sync", "task_ack"]
    text: str | None = Field(default=None, max_length=MAX_MESSAGE_LENGTH)
    code: str | None = Field(default=None, pattern=r"^[0-9]{2}$")
    task_id: int | None = Field(default=None, gt=0, le=2**53 - 1)
    due: float | None = Field(default=None, gt=0, le=2**53 - 1)
    id: str | None = Field(default=None, max_length=64)
