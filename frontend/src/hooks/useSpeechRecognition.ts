import { useCallback, useEffect, useRef, useState } from "react";

interface SpeechRecognitionHook {
  isListening: boolean;
  transcript: string;
  liveInterim: string;
  lastTranscript: string;
  supported: boolean;
  error: string | null;
  start: () => void;
  stop: () => void;
  cancel: () => void;
  clearTranscript: () => void;
}

const SILENCE_TIMEOUT_MS = 800;

export function useSpeechRecognition(
  onResult?: (text: string) => void
): SpeechRecognitionHook {
  const [isListening, setIsListening] = useState(false);
  const [transcript, setTranscript] = useState("");
  const [liveInterim, setLiveInterim] = useState("");
  const [lastTranscript, setLastTranscript] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [supported] = useState(
    () => !!(window.SpeechRecognition || window.webkitSpeechRecognition)
  );
  const recognition = useRef<SpeechRecognition | null>(null);
  const silenceTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const finalBuf = useRef("");
  const interimBuf = useRef("");
  const lastSentRef = useRef("");
  const wantedListening = useRef(false);
  const suppressFlush = useRef(false);
  const onResultRef = useRef(onResult);
  onResultRef.current = onResult;

  const clearTranscript = useCallback(() => {
    setLastTranscript("");
    setTranscript("");
    setLiveInterim("");
    finalBuf.current = "";
    interimBuf.current = "";
    lastSentRef.current = "";
  }, []);

  const flush = useCallback(() => {
    const finalText = finalBuf.current.trim();
    const interimText = interimBuf.current.trim();
    const text = finalText || interimText;
    if (text && text !== lastSentRef.current) {
      lastSentRef.current = text;
      setLastTranscript(text);
      finalBuf.current = "";
      interimBuf.current = "";
      setTranscript("");
      setLiveInterim("");
      onResultRef.current?.(text);
    } else if (text) {
      finalBuf.current = "";
      interimBuf.current = "";
    }
  }, []);

  const clearSilenceTimer = useCallback(() => {
    if (silenceTimer.current !== null) {
      clearTimeout(silenceTimer.current);
      silenceTimer.current = null;
    }
  }, []);

  const resetSilenceTimer = useCallback(() => {
    clearSilenceTimer();
    silenceTimer.current = setTimeout(flush, SILENCE_TIMEOUT_MS);
  }, [clearSilenceTimer, flush]);

  useEffect(() => {
    if (!supported) return;
    const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!Recognition) return;

    const instance = new Recognition();
    instance.continuous = true;
    instance.interimResults = true;
    instance.lang = "en-US";

    instance.onstart = () => {
      if (!wantedListening.current) {
        instance.stop();
        return;
      }
      setIsListening(true);
    };

    instance.onresult = (event: SpeechRecognitionEvent) => {
      let newInterim = "";
      for (let i = event.resultIndex; i < event.results.length; i++) {
        const result = event.results[i];
        if (result.isFinal) {
          finalBuf.current += result[0].transcript;
        } else {
          newInterim += result[0].transcript;
        }
      }
      interimBuf.current = newInterim;
      setLiveInterim(newInterim);
      setTranscript(finalBuf.current + newInterim);
      resetSilenceTimer();
    };

    instance.onerror = (event: { error: string }) => {
      if (event.error !== "no-speech" && event.error !== "aborted") {
        console.warn("SpeechRecognition error:", event.error);
      }
      if (["not-allowed", "service-not-allowed", "audio-capture"].includes(event.error)) {
        setError(event.error);
      }
      wantedListening.current = false;
      setIsListening(false);
      clearSilenceTimer();
    };

    instance.onend = () => {
      wantedListening.current = false;
      setIsListening(false);
      if (suppressFlush.current) {
        suppressFlush.current = false;
        return;
      }
      flush();
    };

    recognition.current = instance;

    return () => {
      instance.onstart = null;
      instance.onresult = null;
      instance.onerror = null;
      instance.onend = null;
      try {
        instance.abort();
      } catch {
        // already stopped
      }
      recognition.current = null;
      clearSilenceTimer();
    };
  }, [supported, resetSilenceTimer, clearSilenceTimer, flush]);

  const start = useCallback(() => {
    if (!supported || !recognition.current || wantedListening.current) return;
    setError(null);
    wantedListening.current = true;
    suppressFlush.current = false;
    finalBuf.current = "";
    interimBuf.current = "";
    lastSentRef.current = "";
    setTranscript("");
    setLiveInterim("");
    try {
      recognition.current.start();
    } catch (error) {
      wantedListening.current = false;
      console.warn("SpeechRecognition start failed:", error);
    }
  }, [supported]);

  const stop = useCallback(() => {
    wantedListening.current = false;
    clearSilenceTimer();
    if (recognition.current) {
      try {
        recognition.current.stop();
      } catch (error) {
        console.warn("SpeechRecognition stop failed:", error);
      }
    }
    setIsListening(false);
    flush();
  }, [clearSilenceTimer, flush]);

  const cancel = useCallback(() => {
    wantedListening.current = false;
    suppressFlush.current = true;
    clearSilenceTimer();
    finalBuf.current = "";
    interimBuf.current = "";
    setTranscript("");
    setLiveInterim("");
    if (recognition.current) {
      try {
        recognition.current.abort();
      } catch (error) {
        console.warn("SpeechRecognition abort failed:", error);
      }
    }
    setIsListening(false);
  }, [clearSilenceTimer]);

  return {
    isListening,
    transcript,
    liveInterim,
    lastTranscript,
    supported,
    error,
    start,
    stop,
    cancel,
    clearTranscript,
  };
}
