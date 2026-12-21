import { useEffect, useRef, useState } from "react";
import type { VoiceMode } from "../voice";

const FINAL_SETTLE_MS = 350;

// Each listening mode owns its recognizer. Late audio from an old mode must
// never cross into a new command or confirmation window.
export function useSpeechRecognition(mode: VoiceMode, onResult: (text: string) => void) {
  const [isListening, setIsListening] = useState(false);
  const [liveInterim, setLiveInterim] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [supported] = useState(() => !!(window.SpeechRecognition || window.webkitSpeechRecognition));
  const callback = useRef(onResult);
  const currentMode = useRef(mode);
  callback.current = onResult;
  currentMode.current = mode;

  useEffect(() => {
    const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    setLiveInterim("");
    setIsListening(false);
    setError(null);
    if (!Recognition || mode === "off") return;

    let active = true;
    let session: SpeechRecognition | undefined;
    let restart: number | undefined;
    let settle: number | undefined;
    let failures = 0;
    const valid = () => active && mode === currentMode.current;

    function launch() {
      if (!valid() || !Recognition) return;
      const mic = new Recognition();
      session = mic;
      mic.continuous = true;
      mic.interimResults = true;
      mic.lang = "en-US";
      let finalized = "";
      let interim = "";
      let processed = 0;
      const live = () => valid() && session === mic;
      const flush = () => {
        if (!live() || interim || !finalized) return;
        const text = finalized;
        finalized = "";
        callback.current(text);
      };

      function finish(reason?: string) {
        if (!live()) return;
        window.clearTimeout(settle);
        if (!reason) flush();
        session = undefined;
        setIsListening(false);
        setLiveInterim("");
        if (reason && ["not-allowed", "service-not-allowed", "audio-capture", "language-not-supported"].includes(reason)) {
          setError(reason);
          return;
        }
        if (reason && !["aborted", "no-speech"].includes(reason)) {
          failures += 1;
          setError(reason);
        }
        restart = window.setTimeout(launch, Math.min(15000, 400 * 2 ** Math.min(failures, 6)));
      }

      mic.onstart = () => {
        if (!live()) return;
        setError(null);
        setIsListening(true);
      };
      mic.onresult = (event) => {
        if (!live()) return;
        failures = 0;
        interim = "";
        for (let i = processed; i < event.results.length; i++) {
          const result = event.results[i];
          if (result.isFinal) {
            finalized = (finalized + " " + result[0].transcript).trim();
            processed = i + 1;
          } else {
            interim += result[0].transcript;
          }
        }
        // Avoid rendering ambient conversations, including while CIPHER is talking.
        if (mode === "command") setLiveInterim(interim);
        window.clearTimeout(settle);
        if (!interim && finalized) settle = window.setTimeout(flush, FINAL_SETTLE_MS);
      };
      mic.onend = () => finish();
      mic.onerror = (event) => finish(event.error);
      try {
        mic.start();
      } catch {
        finish("start failed");
      }
    }

    // Leave a small gap after speech so the speaker tail cannot answer a prompt.
    restart = window.setTimeout(launch, mode === "stop" ? 100 : 350);
    return () => {
      active = false;
      window.clearTimeout(restart);
      window.clearTimeout(settle);
      if (session) {
        session.onstart = session.onresult = session.onend = session.onerror = null;
        try { session.abort(); } catch { /* Already stopped */ }
      }
    };
  }, [mode]);

  return { supported, error, isListening, liveInterim };
}
