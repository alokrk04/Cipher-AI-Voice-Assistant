import { useCallback, useEffect, useRef, useState } from "react";
import ParticleOrb from "./components/ParticleOrb";
import StatusBar from "./components/StatusBar";
import { useWebSocket } from "./hooks/useWebSocket";
import { useSpeechRecognition } from "./hooks/useSpeechRecognition";
import { useSpeechSynthesis } from "./hooks/useSpeechSynthesis";
import type { OrbState } from "./three/colors";

type TranscriptEntry = { role: "user" | "assistant"; text: string };
type Confirmation = { id: string; action: string; text: string };

const ORB_STATES: OrbState[] = ["idle", "listening", "thinking", "speaking"];

export default function App() {
  const [awake, setAwake] = useState(false);
  const [state, setState] = useState<OrbState>("idle");
  const [transcript, setTranscript] = useState<TranscriptEntry[]>([]);
  const [textInput, setTextInput] = useState("");
  const [confirmation, setConfirmation] = useState<Confirmation | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [micPaused, setMicPaused] = useState(false);
  const fragmentBuf = useRef("");
  const hasFragments = useRef(false);
  const transcriptEndRef = useRef<HTMLDivElement>(null);
  const textInputRef = useRef<HTMLInputElement>(null);

  const handleSpeechDone = useCallback(() => {
    setState((prev) => (prev === "speaking" ? "idle" : prev));
  }, []);

  const speech = useSpeechSynthesis(handleSpeechDone);

  const handleMessage = useCallback(
    (data: Record<string, unknown>) => {
      const type = data.type as string;

      if (type === "state") {
        const next = data.state as OrbState;
        if (!ORB_STATES.includes(next)) return;
        if (next === "speaking" && !speech.supported) {
          setState("idle");
        } else if (next === "idle" && speech.isSpeaking) {
          setState("speaking");
        } else {
          setState(next);
        }
        return;
      }

      if (type === "fragment") {
        const text = typeof data.text === "string" ? data.text : "";
        if (!text) return;
        hasFragments.current = true;
        fragmentBuf.current = fragmentBuf.current ? `${fragmentBuf.current} ${text}` : text;
        speech.enqueue(text);
        setState(speech.supported ? "speaking" : "thinking");
        setTranscript((prev) => {
          const copy = [...prev];
          if (copy.length > 0 && copy[copy.length - 1].role === "assistant") {
            copy[copy.length - 1] = { role: "assistant", text: fragmentBuf.current };
          } else {
            copy.push({ role: "assistant", text: fragmentBuf.current });
          }
          return copy;
        });
        return;
      }

      if (type === "response") {
        const text = typeof data.text === "string" ? data.text : "";
        if (!text) return;
        if (!hasFragments.current) {
          speech.enqueue(text);
        }
        hasFragments.current = false;
        fragmentBuf.current = "";
        setState(speech.supported ? "speaking" : "idle");
        setTranscript((prev) => {
          const copy = [...prev];
          if (copy.length > 0 && copy[copy.length - 1].role === "assistant") {
            copy[copy.length - 1] = { role: "assistant", text };
          } else {
            copy.push({ role: "assistant", text });
          }
          return copy;
        });
        return;
      }

      if (type === "confirmation") {
        const id = typeof data.id === "string" ? data.id : "";
        const text = typeof data.text === "string" ? data.text : "Confirm this action?";
        if (!id) return;
        setConfirmation({ id, action: String(data.action ?? ""), text });
        setTranscript((prev) => [...prev, { role: "assistant", text }]);
        if (speech.supported) {
          speech.speak(text);
          setState("speaking");
        } else {
          setState("idle");
        }
        return;
      }

      if (type === "cancelled") {
        const text = typeof data.text === "string" ? data.text : "Action cancelled.";
        setConfirmation(null);
        setTranscript((prev) => [...prev, { role: "assistant", text }]);
        setState("idle");
        return;
      }

      if (type === "error") {
        const text = typeof data.text === "string" ? data.text : "Something went wrong.";
        console.error("CIPHER error:", text);
        speech.stop();
        setNotice(text);
        setConfirmation(null);
        setState("idle");
      }
    },
    [speech]
  );

  const ws = useWebSocket(handleMessage);

  const sendTranscript = useCallback(
    (raw: string) => {
      const text = raw.trim();
      if (!text) return;
      if (!ws.isConnected) {
        setNotice("Not connected to CIPHER. Reconnecting...");
        ws.connect();
        return;
      }

      speech.stop();
      setMicPaused(false);
      setConfirmation(null);
      setNotice(null);
      hasFragments.current = false;
      fragmentBuf.current = "";
      setTranscript((prev) => [...prev, { role: "user", text }]);

      if (!ws.send({ type: "transcript", text })) {
        setNotice("Could not send that message. Please try again.");
        setState("idle");
        return;
      }
      setState("thinking");
    },
    [speech, ws]
  );

  const handleTextSubmit = useCallback(
    (event: React.FormEvent) => {
      event.preventDefault();
      const text = textInput.trim();
      if (!text) return;
      setTextInput("");
      sendTranscript(text);
    },
    [sendTranscript, textInput]
  );

  const recognition = useSpeechRecognition(
    useCallback((text: string) => sendTranscript(text), [sendTranscript])
  );
  const { cancel: cancelRecognition, start: startRecognition } = recognition;

  const handleWake = useCallback(() => {
    speech.warmup();
    ws.connect();
    setAwake(true);
    setMicPaused(false);
    setTimeout(() => textInputRef.current?.focus(), 100);
  }, [speech, ws]);

  const handleMicClick = useCallback(() => {
    if (recognition.isListening) {
      setMicPaused(true);
      recognition.stop();
    } else {
      setMicPaused(false);
      recognition.start();
    }
  }, [recognition]);

  const handleConfirm = useCallback(() => {
    if (!confirmation) return;
    speech.stop();
    if (!ws.send({ type: "confirm", id: confirmation.id })) {
      setNotice("Could not confirm the action. Please try again.");
      setState("idle");
      return;
    }
    setTranscript((prev) => [...prev, { role: "user", text: "Confirm" }]);
    setConfirmation(null);
    setState("thinking");
  }, [confirmation, speech, ws]);

  const handleCancel = useCallback(() => {
    if (!confirmation) return;
    speech.stop();
    if (!ws.send({ type: "cancel", id: confirmation.id })) {
      setNotice("Could not cancel the action. Please try again.");
      setState("idle");
      return;
    }
    setTranscript((prev) => [...prev, { role: "user", text: "Cancel" }]);
    setConfirmation(null);
    setState("idle");
  }, [confirmation, speech, ws]);

  useEffect(() => {
    if (!awake || !ws.isConnected || state !== "idle" || confirmation !== null) {
      cancelRecognition();
    }
  }, [awake, ws.isConnected, state, confirmation, cancelRecognition]);

  useEffect(() => {
    if (
      !awake ||
      !ws.isConnected ||
      state !== "idle" ||
      speech.isSpeaking ||
      confirmation ||
      micPaused
    ) {
      return;
    }
    if (recognition.isListening || !recognition.supported || recognition.error) return;

    const timer = setTimeout(() => startRecognition(), 500);
    return () => clearTimeout(timer);
  }, [
    awake,
    ws.isConnected,
    state,
    speech.isSpeaking,
    confirmation,
    micPaused,
    recognition.isListening,
    recognition.supported,
    recognition.error,
    startRecognition,
  ]);

  useEffect(() => {
    if (!notice) return;
    const timer = setTimeout(() => setNotice(null), 6000);
    return () => clearTimeout(timer);
  }, [notice]);

  useEffect(() => {
    transcriptEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [transcript, recognition.liveInterim, textInput]);

  const displayState: OrbState = recognition.isListening && state === "idle" ? "listening" : state;
  const micDisabled =
    !recognition.supported ||
    !ws.isConnected ||
    state === "thinking" ||
    state === "speaking" ||
    confirmation !== null;

  return (
    <>
      <ParticleOrb state={awake ? displayState : "idle"} />
      {!speech.supported && (
        <div className="banner warn">Speech synthesis is unavailable. Responses will appear as text.</div>
      )}
      {!recognition.supported && (
        <div className="banner warn">Speech recognition is unavailable. Use the text input.</div>
      )}
      {recognition.supported && recognition.error && (
        <div className="banner warn">
          Microphone unavailable ({recognition.error}). Allow microphone access or use the text input.
        </div>
      )}
      {notice && (
        <div className="banner error" role="alert">
          {notice}
          <button className="banner-close" onClick={() => setNotice(null)} aria-label="Dismiss">
            x
          </button>
        </div>
      )}

      {!awake ? (
        <div className="wake-overlay">
          <div className="orb-fallback">CIPHER</div>
          <p className="wake-subtitle">AI Assistant for macOS</p>
          <button onClick={handleWake} className="wake-btn">
            Activate System
          </button>
        </div>
      ) : (
        <div className="overlay">
          <StatusBar state={displayState} />
          <button
            onClick={handleMicClick}
            className="mic-btn"
            disabled={micDisabled}
            aria-pressed={recognition.isListening}
          >
            {recognition.isListening ? "Listening..." : "Speak"}
          </button>

          {confirmation && (
            <div className="confirmation-panel" role="alertdialog" aria-label="Confirmation required">
              <p>{confirmation.text}</p>
              <div className="confirmation-actions">
                <button className="confirm-btn" onClick={handleConfirm}>
                  Confirm
                </button>
                <button className="cancel-btn" onClick={handleCancel}>
                  Cancel
                </button>
              </div>
            </div>
          )}

          <div className="transcript" aria-live="polite">
            {transcript.map((entry, index) => (
              <div key={index} className={entry.role}>
                <strong>{entry.role === "user" ? "You" : "CIPHER"}:</strong> {entry.text}
              </div>
            ))}
            {recognition.liveInterim && (
              <div className="user interim">
                <strong>You:</strong> {recognition.liveInterim}
              </div>
            )}
            <div ref={transcriptEndRef} />
          </div>

          <form className="input-bar" onSubmit={handleTextSubmit}>
            <input
              ref={textInputRef}
              type="text"
              className="text-input"
              placeholder="Type a message..."
              value={textInput}
              onChange={(event) => setTextInput(event.target.value)}
              autoComplete="off"
            />
            <button type="submit" className="send-btn" disabled={!textInput.trim()}>
              Send
            </button>
          </form>
        </div>
      )}
    </>
  );
}
