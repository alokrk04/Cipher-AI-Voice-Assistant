import { useEffect, useRef, useState } from "react";
import ParticleOrb from "./components/ParticleOrb";
import StatusBar from "./components/StatusBar";
import { useAgenda, type Agenda } from "./hooks/useAgenda";
import { useWebSocket } from "./hooks/useWebSocket";
import { useSpeechRecognition } from "./hooks/useSpeechRecognition";
import { useSpeechSynthesis } from "./hooks/useSpeechSynthesis";
import { parseVoice, type VoiceMode } from "./voice";
import type { OrbState } from "./three/colors";

type Entry = { role: "user" | "assistant" | "reminder"; text: string };
type Confirmation = { id: string; code: string; text: string; expires: number };

const EXAMPLES = ["Set a timer for five minutes", "List my tasks", "Run command uptime"];
const clock = new Intl.DateTimeFormat(undefined, {
  weekday: "short", day: "numeric", month: "short", hour: "numeric", minute: "2-digit",
});

export default function App() {
  const [active, setActive] = useState(false);
  const [voice, setVoice] = useState(false);
  const [armed, setArmed] = useState(false);
  const [waiting, setWaiting] = useState(false);
  const [confirmation, setConfirmation] = useState<Confirmation | null>(null);
  const [notice, setNotice] = useState("");
  const [entries, setEntries] = useState<Entry[]>([]);
  const [input, setInput] = useState("");
  const [agenda, setAgenda] = useState<Agenda | null>(null);
  const end = useRef<HTMLDivElement>(null);
  const sending = useRef(false);
  const quietTurn = useRef(false);
  const partial = useRef("");
  const speech = useSpeechSynthesis();
  const ws = useWebSocket(handleMessage);

  function append(role: Entry["role"], text: string, replace = false) {
    setEntries((list) => {
      const prev = replace && list[list.length - 1]?.role === role ? list.slice(0, -1) : list;
      return [...prev.slice(-99), { role, text }];
    });
  }

  function say(text: string) {
    if (voice && speech.supported) speech.speak(text);
  }

  function handleMessage(data: Record<string, unknown>) {
    const text = typeof data.text === "string" ? data.text : "";
    if (data.type === "tasks" && Array.isArray(data.items) && typeof data.now === "number") {
      setAgenda({ items: data.items, now: data.now });
      return;
    }
    if (data.type === "tasks_error") {
      setNotice("Could not refresh scheduled alerts. Retrying shortly.");
      return;
    }
    if (data.type === "fragment") {
      if (!text) return;
      const started = !!partial.current;
      partial.current = started ? partial.current + " " + text : text;
      append("assistant", partial.current, started);
      if (voice && !quietTurn.current) speech.enqueue(text);
      return;
    }
    // The UI owns audio state. A server 'idle' frame cannot end local playback.
    if (data.type === "state") return;
    sending.current = false;
    setWaiting(false);
    if (data.type === "confirmation" && typeof data.id === "string" && typeof data.code === "string") {
      const code = data.code;
      setConfirmation({ id: data.id, code, text, expires: Date.now() + Number(data.expires_in) * 1000 });
      append("assistant", text);
      say(text + " To approve, say confirm followed by the number " + code + ". Or say cancel.");
    } else if (data.type === "response") {
      append("assistant", text, !!partial.current);
      if (!partial.current && !quietTurn.current) say(text);
    } else if (data.type === "cancelled" || data.type === "error") {
      setConfirmation(null);
      append("assistant", text);
      say(text);
    }
    partial.current = "";
  }

  const stopSpeech = speech.stop;
  useEffect(() => {
    if (ws.isConnected) return;
    stopSpeech();
    setArmed(false);
    setConfirmation(null);
    setWaiting(false);
    setAgenda(null);
    sending.current = false;
    partial.current = "";
  }, [ws.isConnected, stopSpeech]);

  function send(data: Record<string, unknown>, label: string) {
    if (sending.current) return;
    if (!ws.send(data)) {
      setNotice("Reconnecting. Please repeat your request once connected.");
      ws.connect();
      return;
    }
    sending.current = true;
    quietTurn.current = false;
    partial.current = "";
    stopSpeech();
    setArmed(false);
    setNotice("");
    setWaiting(true);
    setConfirmation(null);
    append("user", label);
  }

  function submit(text: string) {
    if (text.trim() && !confirmation) send({ type: "transcript", text: text.trim() }, text.trim());
  }

  function decide(type: "confirm" | "cancel" | "voice_confirm", code?: string) {
    if (!confirmation) return;
    send({ type, id: confirmation.id, code }, type === "cancel" ? "Cancel" : "Confirm");
  }

  useEffect(() => {
    if (!confirmation) return;
    const timer = window.setTimeout(() => {
      if (sending.current) return;
      stopSpeech();
      setConfirmation(null);
      ws.send({ type: "cancel", id: confirmation.id });
      setNotice("Approval expired. Ask again to try another time.");
    }, Math.max(0, confirmation.expires - Date.now()));
    return () => window.clearTimeout(timer);
  }, [confirmation, stopSpeech, ws.send]);

  const talking = speech.isSpeaking || speech.busy();
  const mode: VoiceMode = !active || !voice || !ws.isConnected ? "off"
    : talking ? (confirmation || armed ? "off" : "stop")
    : waiting ? "off"
    : confirmation ? "approval"
    : armed ? "command" : "wake";

  const recognition = useSpeechRecognition(mode, (raw) => {
    if (speech.busy() && mode !== "stop") return;
    const action = parseVoice(raw, mode, confirmation?.code);
    switch (action.type) {
      case "wake":
        setArmed(true);
        say("I'm listening.");
        break;
      case "command":
        submit(action.text);
        break;
      case "mute":
        quietTurn.current = true;
        stopSpeech();
        setVoice(false);
        setArmed(false);
        if (confirmation) decide("cancel");
        break;
      case "cancel":
        if (confirmation) decide("cancel");
        else {
          setArmed(false);
          say("Standing by.");
        }
        break;
      case "stop":
        quietTurn.current = true;
        stopSpeech();
        break;
      case "approve":
        decide("voice_confirm", action.code);
        break;
      case "retry":
        say("Say confirm followed by " + confirmation?.code + ", or say cancel.");
        break;
    }
  });

  useEffect(() => {
    if (mode !== "command") return;
    const timer = window.setTimeout(() => setArmed(false), 12000);
    return () => window.clearTimeout(timer);
  }, [mode]);

  const tasks = useAgenda(ws.isConnected, !waiting && !talking && !confirmation && !armed, agenda, ws.send, (text) => {
    append("reminder", text);
    say(text);
  });

  function activate(handsFree: boolean) {
    if (handsFree) speech.warmup();
    setActive(true);
    setVoice(handsFree);
    ws.connect();
  }

  function toggleVoice() {
    if (voice) {
      setVoice(false);
      setArmed(false);
      stopSpeech();
    } else {
      speech.warmup();
      setVoice(true);
      if (!ws.isConnected) ws.connect();
    }
  }

  useEffect(() => {
    end.current?.scrollIntoView({ block: "nearest" });
  }, [entries, recognition.liveInterim]);

  const state: OrbState = talking ? "speaking" : waiting ? "thinking"
    : recognition.isListening ? "listening" : "idle";
  const status = !ws.isConnected ? "Connecting…"
    : talking ? "Speaking" : waiting ? "Working…"
    : !voice ? "Voice off" : recognition.error ? "Mic unavailable"
    : !recognition.isListening ? "Starting mic…"
    : confirmation ? "Awaiting approval" : armed ? "Listening" : "Ready for “Hey Cipher”";

  return (
    <>
      <ParticleOrb state={active ? state : "idle"} />
      {!active ? (
        <main className="wake-overlay">
          <h1>Cipher</h1>
          <p>Say “Hey Cipher” to start a task, run a command or ask a question.</p>
          {recognition.supported ? (
            <button onClick={() => activate(true)} className="wake-btn">Enable hands-free</button>
          ) : <p>Speech recognition is unavailable in this browser. Try Chrome or use the keyboard.</p>}
          <button className="text-btn" onClick={() => activate(false)}>Use keyboard only</button>
          <small>Hands-free keeps the mic active for wake words. Your browser may process speech online.</small>
        </main>
      ) : (
        <main className="overlay">
          <header>
            <strong className="brand">Cipher</strong>
            <StatusBar state={state} label={status} />
            <button onClick={toggleVoice} className="mic-btn" disabled={!recognition.supported} aria-pressed={voice}>
              {voice ? "Turn voice off" : "Enable voice"}
            </button>
          </header>
          {notice && <div className="banner" role="alert">{notice}<button onClick={() => setNotice("")}>Dismiss</button></div>}
          {!ws.isConnected && <button className="text-btn" onClick={ws.connect}>Reconnect</button>}
          {voice && recognition.error && (
            <div className="banner" role="alert">
              Mic error ({recognition.error}). Check permissions and network, then turn voice off and on.
            </div>
          )}
          {voice && !speech.supported && <div className="banner">Speech output unavailable. Replies will appear below.</div>}
          <section className="voice-stage">
            {confirmation ? (
              <div className="confirmation-panel" role="alertdialog" aria-label="Confirmation required">
                <p>{confirmation.text}</p>
                {voice && <p>Say <b>“Confirm {confirmation.code}”</b> or “Cancel” after the prompt.</p>}
                <div className="confirmation-actions">
                  <button className="confirm-btn" onClick={() => decide("confirm")}>Confirm</button>
                  <button className="cancel-btn" onClick={() => decide("cancel")}>Cancel</button>
                </div>
              </div>
            ) : (
              <div className="guide">
                <h2>{talking ? "Speaking" : waiting ? "One moment…" : armed ? "What do you need?" : voice ? "Hey Cipher…" : "What do you need?"}</h2>
                {talking ? <button className="text-btn" onClick={() => { quietTurn.current = true; stopSpeech(); }}>Stop speech · Say “Hey Cipher, stop”</button>
                  : armed ? <p>Say one request or “cancel”</p>
                  : !waiting && <div className="examples">{EXAMPLES.map((example) => <span key={example}>{example}</span>)}</div>}
              </div>
            )}
          </section>
          <section className="conversation">
            {tasks.length > 0 && (
              <div className="agenda">
                <span>Up next · {tasks.length}</span>
                <strong>{tasks[0].title}</strong>
                <time>{clock.format(tasks[0].due * 1000)}</time>
              </div>
            )}
            <div className="transcript" aria-live="polite" role="log">
              {entries.map((entry, index) => (
                <div key={index} className={entry.role}>
                  <strong>{entry.role === "user" ? "You" : entry.role === "reminder" ? "Alert" : "Cipher"}</strong>
                  <span>{entry.text}</span>
                </div>
              ))}
              {recognition.liveInterim && <div className="user interim"><strong>You</strong>{recognition.liveInterim}</div>}
              <div ref={end} />
            </div>
            <form className="input-bar" onSubmit={(event) => {
              event.preventDefault();
              if (waiting || confirmation || !ws.isConnected || !input.trim()) return;
              submit(input);
              setInput("");
            }}>
              <input type="text" className="text-input" aria-label="Message" maxLength={2000}
                placeholder={confirmation ? "Approve or cancel above" : "Type a request…"}
                value={input} onChange={(event) => setInput(event.target.value)} autoComplete="off" />
              <button type="submit" className="send-btn" disabled={waiting || !!confirmation || !ws.isConnected || !input.trim()}>Send</button>
            </form>
          </section>
        </main>
      )}
    </>
  );
}
