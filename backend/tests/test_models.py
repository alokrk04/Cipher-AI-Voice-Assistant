import pytest
from pydantic import ValidationError

from models import WSMessage


def test_valid_transcript_message():
    message = WSMessage(type="transcript", text="hello")
    assert message.text == "hello"


def test_valid_confirm_message():
    message = WSMessage(type="confirm", id="abc")
    assert message.id == "abc"


@pytest.mark.parametrize(
    "payload",
    [
        {"type": "unknown"},
        {"type": "transcript", "extra": True},
        {"text": "missing type"},
    ],
)
def test_invalid_messages_are_rejected(payload):
    with pytest.raises(ValidationError):
        WSMessage.model_validate(payload)
