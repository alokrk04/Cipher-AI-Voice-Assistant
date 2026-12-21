# CIPHER hands-free assistant

On a configured Mac, run `./cipher voice` from this directory. Keep the terminal open. In Chrome select **Enable hands-free** and allow microphone access. Use one active CIPHER tab. Wait for **Ready for “Hey Cipher”**.

Say **“Hey Cipher, open Calculator”** without pausing. A short tone and **Listening** signal that the browser heard the name. You can also say **“Hey Cipher”** by itself and give one request within 12 seconds. The microphone stays open between the name and your request. CIPHER acts only on final transcripts and returns to standby after each reply.

Use **“Hey Cipher, stop”** during ordinary playback to silence the reply. This does not undo a command or cancel a running model request. **“Hey Cipher, stop listening”** turns voice off until you select **Enable voice**.

For actions that need approval, listen to the readback. If asked for 42, say **“Confirm forty-two”** or **“Cancel”** after the prompt ends. The number changes on each request and expires after 60 seconds by default. Buttons also work. The code guards against accidental responses. It does not identify the speaker. Anyone within earshot can use the assistant. Turn voice off in shared spaces.

## Try saying “Hey Cipher” followed by one of these requests

| Request | Result |
|---|---|
| Set a timer for five minutes | Starts a local timer |
| Remind me to stretch in ten minutes | Saves a one-time CIPHER alert |
| Schedule a task to call Alex tomorrow at 5 PM | Saves an alert in computer-local time |
| Remind me to review my plan every Monday at 9 AM | Weekly reminder. “Every day” also works |
| List my tasks | Reads up to eight upcoming CIPHER tasks and their IDs |
| Cancel task number two | Reads back the task for approval, including repeats |
| Add an Apple reminder to pack tomorrow at 8 AM | Creates a dated macOS reminder after approval |
| Schedule a meeting with Alex tomorrow at 2 PM for 30 minutes | Adds an event to the first writable Apple calendar after approval. No invitations are sent |
| List my commands | Reads the enabled command aliases |
| Run command uptime | Requests a one-time approval and reads the output |
| Open Calculator | Opens a desktop app |
| Search Google for hiking trails | Opens a browser search |
| Take a note called groceries | Creates an Apple note after approval |
| Send an email to Alex at example dot com saying See you at noon | Reads back the recipient and message before sending through Apple Mail |
| Run shortcut Start Work | Runs that Apple Shortcut if explicitly enabled |

Local timers, alarms and tasks use SQLite. Keep the computer awake, the app connected and voice enabled for spoken alerts. Browser suspension, active turns and pending approvals can delay them. Overdue alerts appear on reconnect and missed repeats collapse into one alert. One-time alerts clear after presentation. Task titles are never executed. For an alert after closing CIPHER use **Add an Apple reminder** and enable Reminders notifications on the Mac. For Apple lists say “show my Apple reminders” or “what's on my calendar today.”

## Install and run

Use Python 3.12 and Node 20 or later. On macOS run these commands from the repository root.

```sh
python3 -m venv backend/.venv
backend/.venv/bin/python -m pip install -r backend/requirements-dev.txt
(cd frontend && npm ci)
./cipher voice
```

Use `./cipher status` to check the servers and `./cipher stop` to stop them. The launcher uses ports 5173 and 8765. Grant macOS Automation, Accessibility or Screen Recording permissions only for the actions you use. System permission prompts can require manual approval.

On Windows use PowerShell and run the frontend in a second terminal.

```powershell
python -m venv backend/.venv
backend\.venv\Scripts\python.exe -m pip install -r backend/requirements-dev.txt
backend\.venv\Scripts\python.exe backend/main.py
```

```powershell
cd frontend
npm ci
npm run dev
```

Open http://127.0.0.1:5173 in Chrome. Windows supports browser speech, CIPHER tasks, chat, website searches, opening Calculator, Notepad, Paint and File Explorer, and confirmed date, uptime and whoami requests. Apple automation requires macOS.

## Personalize and protect your assistant

Use a fresh private `backend/.env` based on [.env.example](.env.example). Rotate any credential previously published in Git. Keep the servers on loopback on a trusted single-user machine. Other local processes may access history. The wake phrase is a filter over browser recognition. Your browser may send audio to its speech service even in standby. **Use keyboard only** avoids the microphone and speech playback.

- Built-in commands and scheduling work without an LLM. For local chat, install Ollama, start its server and run `ollama pull llama3.2` if the model is missing. Set `OLLAMA_MODEL` to select a different installed tag. When launching a fresh backend, `./cipher voice` can start a private Ollama on loopback if the default daemon cannot find a model already in `~/.ollama/models`. It leaves custom endpoints alone.
- Gemini requires both `CLOUD_ENABLED=true` and `GEMINI_API_KEY`. This allows current prompts to leave the computer on cloud routes or local failure. Retrieved history stays local.
- Set `TERMINAL_ALLOWED_COMMANDS=` to disable terminal actions. The allowlist can only narrow the built-in argument forms. Neither speech nor model output can supply arbitrary shell scripts.
- For personal workflows create a shortcut in Apple's Shortcuts app, set `ALLOWED_SHORTCUTS=Start Work,Focus Mode` to your exact trusted names, and restart CIPHER. Review the effects of each shortcut. CIPHER passes no dictated arguments.

## Architecture and verification

```text
Browser speech → partial wake match → local tone and listening indicator
               → final transcript → wake or approval gate → WebSocket
  → FastAPI intent rules → SQLite alerts, approved tools or streaming Ollama
  ← reminders and response fragments → transcript, orb and speech queue
```

In the backend virtual environment run `python -m pytest` and `python -m scripts.bench_stream` from `backend`. Run `npm run test:voice` from `frontend` with Chrome installed. The browser tests build the UI and use a separate server on port 18765, simulated audio, mocked actions and a temporary database.

A synthetic run of 30 turns with 20 simulated frames spaced 10 ms apart measured first fragment p50/p95 of 33.3/33.5 ms and completion of 221.7/222.8 ms. This measures scheduling only. See the [voice pipeline audit](docs/voice-pipeline.md) for wake timing, remaining risks and the device checklist.

## Validation and engineering roadmap

- [x] Cover core actions, confirmations, scheduling and browser speech with automated tests.
- [x] Document setup, platform limits, local storage and a repeatable streaming benchmark.
- [ ] Verify fresh installs on Apple Silicon and Windows with physical microphones and speakers.
- [ ] Publish a demo and live latency measurements with device, model and test audio details.
