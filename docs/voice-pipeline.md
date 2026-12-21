# CIPHER voice pipeline audit

## 1. What happens after “Hey Cipher”

`./cipher voice` starts the local services. In `frontend/src/App.tsx`, **Enable hands-free** enables audio output and connects the WebSocket. Chrome handles microphone capture, voice activity detection, speech endpoints and recognition. CIPHER receives text events. Chrome may process audio online even when Ollama is local.

The browser previews an addressed partial result, then sends a final request through `/ws`. In `backend/routers/websocket.py`, each connection owns its pending approval. `services/task_planning.py` routes built-in requests to tools before model inference. Ollama emits phrases through `services/streaming.py`. The browser queues speech and owns the listening, waiting and playback states.

| Severity | File or module | Issue | Fix |
|---|---|---|---|
| High | `useSpeechRecognition.ts`, `App.tsx` | Two 350 ms waits, a spoken acknowledgment and a mic restart could lose the start of a command. | Fixed. Cue on the first partial name, keep one mic and send a completed command immediately. |
| High | `voice.ts`, `action_policy.py` | Recognition can revise words. A nearby speaker can also request an action. | Only final transcripts dispatch. Keep exact argument lists, expiring approvals and readbacks. A spoken code cannot verify identity. |
| High | `useWebSocket.ts` | After sleep a dropped connection could take up to 30 seconds between retries. | Fixed. Retry from 200 ms up to 5 seconds and retry on return to the tab. Discard old wake and approval state. |
| Medium | `websocket.py`, `useSpeechSynthesis.ts` | Stopping speech silences the queue but the server may still be generating. The receive loop awaits the turn. | For full interruption, isolate model generation in a cancellable task with a turn ID. Reject late fragments. Keep confirmed tool execution separate. |
| Medium | `task_planning.py`, `streaming.py` | A cold model or a long first sentence delays spoken output. | Bypass inference for built-ins, stream sentences and split long output around 120 characters. Benchmark model startup separately. |
| Medium | `system_actions.py`, `main.py` | A restricted launch PATH can hide Mac utilities. Local processes can read `/history`. | Use absolute system paths for Mac helpers, test denied permissions and add per-session authorization before supporting shared machines. |
| Medium | `useSpeechRecognition.ts`, `useWakeTone.ts` | A stale callback can race a new turn. Unreleased audio nodes accumulate over repeated use. | Check mic identity, abort retired sessions, clear timers, disconnect finished tones and close the audio context on mute. |

## 2. Three latency fixes

### Cue on the first words

Prepare Web Audio in the activation click. Inside the recognition effect in `useSpeechRecognition.ts`, use one cue per wake. The indicator can expire independently of the final command.

```ts
function cue() {
  if (cued) return;
  cued = true;
  setAddressed(true);
  latest.current.onWake();
  expiry = window.setTimeout(clearWake, COMMAND_WINDOW_MS);
}
```

### Dispatch only the final command

Inside `launch` in the same hook, keep completed segments when the browser reports a trailing partial. Skip previously processed finals in Chrome's cumulative result list. The call to `consume` previews partial words locally and dispatches a validated final in the same callback.

```ts
mic.onresult = (event) => {
  if (!live()) return;
  failures = 0;
  let interim = "";
  for (let i = processed; i < event.results.length; i++) {
    const result = event.results[i];
    if (result.isFinal) {
      finalized = (finalized + " " + result[0].transcript).trim();
      processed = i + 1;
    } else {
      interim = (interim + " " + result[0].transcript).trim();
    }
  }
  consume(finalized, interim);
  if (!interim) finalized = "";
};
```

### Start speech during generation

Reuse the existing Ollama stream consumer inside an async provider adapter. The caller supplies an async `emit` that sends a phrase to the browser. After the first emission, propagate interruption to avoid replaying the answer.

```python
from services.streaming import consume

async def stream_reply(client, model, prompt, emit):
    payload = {"model": model, "prompt": prompt, "stream": True,
               "options": {"num_predict": 384}}
    async with client.stream("POST", "/api/generate", json=payload) as response:
        response.raise_for_status()
        return await consume(response.aiter_lines(), emit)
```

Keep the overall deadline in `route_to_ollama`. Compare a small 4-bit model with a larger or higher-precision model on the same prompts. Record cold and warm first phrase, peak memory and answer accuracy. For an offline wake path, evaluate an on-device keyword detector with a short rolling audio buffer feeding a streaming recognizer. Measure false wakes and missed first words before changing the default.

## 3. Actions and memory

Keep tool selection in the deterministic router. Pass validated arguments to subprocesses with timeouts. Keep synchronous SQLite and platform calls on worker threads. Conversation memory retains up to 5,000 entries and retrieval normally selects five matches with a 3,000-character history budget. Keep secrets in the ignored `backend/.env`. Rotate any key previously committed. Keep cloud access opt-in.

## 4. Verification checklist

- [ ] In `backend` with the virtual environment active, run `python -m pytest` and `python -m scripts.bench_stream`.
- [ ] In `frontend`, run `npm run test:voice`. Chrome uses simulated recognition, speech output and desktop actions. One run scheduled the tone 1.0 ms after a partial result and sent the command 0.3 ms after a final result. These timestamps exclude capture, recognition, audible playback and app launch.
- [ ] On both target platforms, try “Hey Cipher, open Calculator” in one breath, then in two parts. Verify a single launch. Wait 13 seconds after a bare wake and verify an unaddressed command does nothing.
- [ ] Try “Hey Cipher, stop” during speech. Cancel a terminal request, test a wrong code, disconnect and reconnect, then verify the old approval cannot run.
- [ ] Run 30 turns each with a headset and speakers. Log turn ID, recognition event, send, first fragment and speech start with one browser clock. Keep transcripts, codes and tokens out of timing logs. Use an external recording for actual speech-end to audible-response p50 and p95.
