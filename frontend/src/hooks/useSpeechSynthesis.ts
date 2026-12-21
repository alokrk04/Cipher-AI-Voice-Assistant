import { useCallback, useEffect, useRef, useState } from "react";

export function useSpeechSynthesis() {
  const queue = useRef<string[]>([]);
  const speaking = useRef(false);
  const startScheduled = useRef(false);
  const generation = useRef(0);
  const [isSpeaking, setIsSpeaking] = useState(false);
  const [supported] = useState(() => !!window.speechSynthesis);
  const dequeueRef = useRef<(gen: number) => void>(() => {});
  const watchdog = useRef<number | undefined>(undefined);
  const voiceRef = useRef<SpeechSynthesisVoice | null>(null);

  const dequeue = useCallback((gen: number) => {
    if (gen !== generation.current) return;

    if (queue.current.length === 0) {
      speaking.current = false;
      startScheduled.current = false;
      setIsSpeaking(false);
      return;
    }

    speaking.current = true;
    startScheduled.current = false;
    setIsSpeaking(true);

    const text = queue.current.shift();
    if (!text) {
      dequeueRef.current(gen);
      return;
    }

    const utterance = new SpeechSynthesisUtterance(text);
    utterance.rate = 1.0;
    utterance.pitch = 0.9;
    utterance.volume = 1;
    if (voiceRef.current) utterance.voice = voiceRef.current;

    let finished = false;
    const advance = () => {
      if (finished || gen !== generation.current) return;
      finished = true;
      window.clearTimeout(watchdog.current);
      dequeueRef.current(gen);
    };
    utterance.onend = advance;
    utterance.onerror = (event) => {
      if (gen !== generation.current) return;
      if (event.error !== "canceled" && event.error !== "interrupted") {
        console.warn("speechSynthesis error:", event.error);
      }
      advance();
    };

    // Some browser voices never deliver an end event after a device change.
    watchdog.current = window.setTimeout(() => {
      if (finished || gen !== generation.current) return;
      window.speechSynthesis.cancel();
      advance();
    }, Math.max(15000, text.length * 150));

    try {
      window.speechSynthesis.resume();
      window.speechSynthesis.speak(utterance);
    } catch (error) {
      console.warn("speechSynthesis speak failed:", error);
      advance();
    }
  }, []);

  dequeueRef.current = dequeue;

  const scheduleStart = useCallback(() => {
    if (startScheduled.current || speaking.current) return;
    startScheduled.current = true;
    setIsSpeaking(true);
    const gen = generation.current;
    queueMicrotask(() => {
      if (gen === generation.current) {
        dequeueRef.current(gen);
      }
    });
  }, []);

  useEffect(() => {
    if (!supported) return;
    const load = () => {
      const voices = window.speechSynthesis.getVoices();
      const preferred = voices.find(
        (voice) =>
          voice.lang.startsWith("en") &&
          (voice.name.includes("Google") ||
            voice.name.includes("Premium") ||
            voice.name.includes("Samantha") ||
            voice.name.includes("Daniel"))
      );
      const english = voices.find((voice) => voice.lang.startsWith("en"));
      voiceRef.current = voices.find((v) => v.localService && v.lang.startsWith("en")) || preferred || english || null;
    };
    load();
    window.speechSynthesis.onvoiceschanged = load;
    return () => {
      window.clearTimeout(watchdog.current);
      generation.current += 1;
      queue.current = [];
      window.speechSynthesis.onvoiceschanged = null;
      window.speechSynthesis.cancel();
    };
  }, [supported]);

  const speak = useCallback((text: string) => {
    if (!supported) return;
    generation.current += 1;
    window.clearTimeout(watchdog.current);
    window.speechSynthesis.cancel();
    queue.current = text.match(/[\s\S]{1,140}(?:\s|$)|[\s\S]{1,140}/g) ?? [];
    speaking.current = false;
    startScheduled.current = false;
    setIsSpeaking(false);
    scheduleStart();
  }, [scheduleStart, supported]);

  const enqueue = useCallback((fragment: string) => {
    if (!supported || !fragment.trim()) return;
    queue.current.push(fragment);
    scheduleStart();
  }, [scheduleStart, supported]);

  const warmup = useCallback(() => {
    if (!supported) return;
    try {
      const utterance = new SpeechSynthesisUtterance(" ");
      utterance.volume = 0;
      window.speechSynthesis.speak(utterance);
    } catch {
      // warmup is best-effort
    }
  }, [supported]);

  const stop = useCallback(() => {
    generation.current += 1;
    window.clearTimeout(watchdog.current);
    queue.current = [];
    speaking.current = false;
    startScheduled.current = false;
    setIsSpeaking(false);
    if (supported) window.speechSynthesis.cancel();
  }, [supported]);

  const busy = () => speaking.current || startScheduled.current;
  return { busy, speak, enqueue, stop, warmup, isSpeaking, supported };
}
