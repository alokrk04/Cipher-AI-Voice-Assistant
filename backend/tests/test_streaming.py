import asyncio
import json

import pytest

from services.streaming import InterruptedStream, consume


def test_speech_before_done_and_no_replay():
    spoken = []

    async def speak(text):
        spoken.append(text)

    async def frames():
        yield '{"response":"Hello."}'
        yield '{"response":" Next"}'
        assert spoken == ["Hello."]
        yield '{"response":" phrase", "done":true}'

    assert asyncio.run(consume(frames(), speak)) == "Hello. Next phrase"
    assert spoken == ["Hello.", "Next phrase"]


def test_broken_stream_after_speech():
    async def frames():
        yield '{"response":"Hi! More"}'

    async def speak(text):
        assert text == "Hi!"

    with pytest.raises(InterruptedStream):
        asyncio.run(consume(frames(), speak))


def test_long_output():
    spoken = []

    async def speak(text):
        spoken.append(text)

    async def frames():
        yield json.dumps({"response": "a" * 301, "done": True})

    asyncio.run(consume(frames(), speak))
    assert list(map(len, spoken)) == [120, 120, 61]


def test_websocket_to_mock_speech_queue(monkeypatch):
    import httpx
    from fastapi import WebSocketDisconnect
    from routers import websocket
    from services import task_planning as planner

    events = []

    class Socket:
        headers = {"origin": "http://localhost:5173"}

        async def accept(self):
            pass

        async def receive_text(self):
            if events:
                raise WebSocketDisconnect()
            return json.dumps({"type": "transcript", "text": "hello"})

        async def send_json(self, event):
            events.append(event)

    def ollama(request):
        assert json.loads(request.content)["stream"] is True
        return httpx.Response(200, text='{"response":"Hi! Next"}\n{"response":" part.","done":true}\n')

    async def run():
        async with httpx.AsyncClient(base_url="http://test", transport=httpx.MockTransport(ollama)) as client:
            monkeypatch.setattr(planner, "get_http_client", lambda: client)
            monkeypatch.setattr(planner, "context_string", lambda text: "")
            monkeypatch.setattr(planner, "store_entry", lambda *args: None)
            await websocket.websocket_endpoint(Socket())

    asyncio.run(run())
    assert [e["type"] for e in events] == ["state", "fragment", "fragment", "response", "state"]
    assert [e["text"] for e in events[1:4]] == ["Hi!", "Next part.", "Hi! Next part."]
    assert events[-1]["state"] == "idle"
