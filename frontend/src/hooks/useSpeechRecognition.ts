import { useEffect, useRef, useState } from "react";
import { parseVoice, wakeRequest, type VoiceAction, type VoiceMode } from "../voice";

const COMMAND_WINDOW_MS = 12_000;
type Channel = Exclude<VoiceMode, "command">;

// Stay on the SAME live mic between the wake word and the next command.
// Playback and approval still get isolated recognizers to reject late audio.
export function useSpeechRecognition(
  channel: Channel,
  onAction: (action: VoiceAction) => void,
  onWake: () => void,
  approvalCode?: string,
) {
  const [isListening, setIsListening] = useState(false);
  const [addressed, setAddressed] = useState(false);
  const [liveInterim, setLiveInterim] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [supported] = useState(() => !!(window.SpeechRecognition || window.webkitSpeechRecognition));
  const latest = useRef({ channel, onAction, onWake, approvalCode });
  latest.current = { channel, onAction, onWake, approvalCode };

  useEffect(() => {
    const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    setLiveInterim("");
    setAddressed(false);
    setIsListening(false);
    setError(null);
    if (!Recognition || channel === "off") return;

    let active = true;
    let session: SpeechRecognition | undefined;
    let restart: number | undefined;
    let expiry: number | undefined;
    let failures = 0;
    let armedUntil = 0;
    let cued = false;
    let prefix = "";
    const valid = () => active && channel === latest.current.channel && approvalCode === latest.current.approvalCode;

    function clearWake() {
      window.clearTimeout(expiry);
      armedUntil = 0;
      cued = false;
      prefix = "";
      setAddressed(false);
      setLiveInterim("");
    }

    function cue() {
      if (cued) return;
      cued = true;
      setAddressed(true);
      latest.current.onWake();
      expiry = window.setTimeout(clearWake, COMMAND_WINDOW_MS);
    }

    function listenForNext() {
      cue();
      armedUntil = Date.now() + COMMAND_WINDOW_MS;
      window.clearTimeout(expiry);
      expiry = window.setTimeout(clearWake, COMMAND_WINDOW_MS);
    }

    function consume(final: string, interim: string) {
      // Check wall time too: timers may be delayed in a sleeping/background tab.
      if (armedUntil && Date.now() >= armedUntil) clearWake();
      const mode = armedUntil ? "command" : channel;
      const words = [final, interim].filter(Boolean).join(" ");
      const request = channel === "wake" ? wakeRequest(words) : null;
      if (request !== null) cue();
      if (interim) {
        // Previewing a partial wake NEVER authorizes a subsequent command.
        if (request === null && !armedUntil && cued) clearWake();
        setLiveInterim(request ?? (armedUntil ? [prefix, words].filter(Boolean).join(" ") : ""));
        return;
      }
      setLiveInterim("");
      if (!final) {
        if (!armedUntil) clearWake();
        return;
      }

      let action = parseVoice(words, mode, approvalCode);
      if (action.type === "wake") {
        if (armedUntil) latest.current.onWake();
        prefix = "";
        listenForNext();
        return;
      }
      if (action.type === "ignore" && armedUntil) return;
      // A control like "cancel" or a fresh wake phrase overrides an unfinished request.
      if (prefix && request === null && action.type === "command") {
        action = { type: "command", text: prefix + " " + action.text };
      }
      // A recognizer can finalize "Hey Cipher, open" before the app name.
      // Keep only an incomplete verb for the next final, never background text.
      if (action.type === "command" && /^(?:open|launch|start|run(?: command)?|set(?: a)?|remind me(?: to)?|search for)$/i.test(action.text)) {
        prefix = action.text;
        listenForNext();
        return;
      }
      clearWake();
      if (action.type !== "ignore") latest.current.onAction(action);
    }

    function launch() {
      if (!valid() || !Recognition || session) return;
      const mic = new Recognition();
      session = mic;
      mic.continuous = true;
      mic.interimResults = true;
      mic.lang = "en-US";
      let finalized = "";
      let processed = 0;
      const live = () => valid() && session === mic;

      function finish(reason?: string) {
        if (!live()) return;
        session = undefined;
        setIsListening(false);
        setLiveInterim("");
        if (!armedUntil) clearWake();
        if (reason && ["not-allowed", "service-not-allowed", "audio-capture", "language-not-supported"].includes(reason)) {
          clearWake();
          setError(reason);
          return;
        }
        if (reason && !["aborted", "no-speech"].includes(reason)) {
          failures += 1;
          setError(reason);
        }
        // A normal silence endpoint should not create a long deaf interval.
        const delay = failures ? Math.min(5000, 250 * 2 ** Math.min(failures - 1, 5)) : 40;
        restart = window.setTimeout(launch, delay);
      }

      mic.onstart = () => {
        if (!live()) return;
        setError(null);
        setIsListening(true);
      };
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
      mic.onend = () => finish();
      mic.onerror = (event) => finish(event.error);
      try {
        mic.start();
      } catch {
        finish("start failed");
      }
    }

    // Only the post-readback confirmation window needs an echo guard.
    if (channel === "approval") restart = window.setTimeout(launch, 250);
    else launch();
    return () => {
      active = false;
      window.clearTimeout(restart);
      window.clearTimeout(expiry);
      if (session) {
        session.onstart = session.onresult = session.onend = session.onerror = null;
        try { session.abort(); } catch { /* Already stopped */ }
      }
    };
  }, [channel, approvalCode]);

  return { supported, error, isListening, liveInterim, addressed };
}
