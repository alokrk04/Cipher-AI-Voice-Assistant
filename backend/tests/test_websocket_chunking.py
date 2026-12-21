from routers.websocket import chunk_response


def test_empty_response_has_no_chunks():
    assert chunk_response("   ") == []


def test_short_response_is_one_chunk():
    assert chunk_response("Your battery is at 85%.") == ["Your battery is at 85%."]


def test_long_response_chunks_respect_limit():
    text = (
        "Your battery is at 85%, charging. Approximately four hours remaining. "
        "You are connected to a fast Wi-Fi network. The current volume is 40 percent. "
        "Anything else I can help you with today?"
    )
    chunks = chunk_response(text, max_length=60)
    assert len(chunks) > 1
    assert all(len(chunk) <= 60 for chunk in chunks)
    assert " ".join(chunks) == " ".join(text.split())


def test_chunking_preserves_short_sentences():
    text = "Hi. Bye."
    assert chunk_response(text) == [text]
