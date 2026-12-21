import { useCallback, useEffect, useRef, useState } from "react";

export function useSpeechSynthesis(onDone?: () => void) {
  const queue = useRef<string[]>([]);
  const speaking = useRef(false);
  const startScheduled = useRef(false);
  const generation = useRef(0);
  const [isSpeaking, setIsSpeaking] = useState(false);
  const [supported] = useState(() => !!window.speechSynthesis);
  const dequeueRef = useRef<(gen: number) => void>(() => {});
  const onDoneRef = useRef(onDone);
  onDoneRef.current = onDone;
  const voiceRef = useRef<SpeechSynthesisVoice | null>(null);

  const dequeue = useCallback((gen: number) => {
    if (gen !== generation.current) return;

    if (queue.current.length === 0) {
      speaking.current = false;
      startScheduled.current = false;
      setIsSpeaking(false);
      onDoneRef.current?.();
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

    utterance.onend = () => {
      if (gen === generation.current) dequeueRef.current(gen);
    };
    utterance.onerror = (event) => {
      if (gen !== generation.current) return;
      if (event.error !== "canceled" && event.error !== "interrupted") {
        console.warn("speechSynthesis error:", event.error);
      }
      dequeueRef.current(gen);
    };

    try {
      window.speechSynthesis.resume();
      window.speechSynthesis.speak(utterance);
    } catch (error) {
      console.warn("speechSynthesis speak failed:", error);
      dequeueRef.current(gen);
    }
  }, []);

  dequeueRef.current = dequeue;

  const scheduleStart = useCallback(() => {
    if (startScheduled.current || speaking.current) return;
    startScheduled.current = true;
    const gen = generation.current;
    setTimeout(() => {
      if (gen === generation.current) {
        dequeueRef.current(gen);
      }
    }, 50);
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
      voiceRef.current = preferred || english || null;
    };
    load();
    window.speechSynthesis.onvoiceschanged = load;
    return () => {
      window.speechSynthesis.onvoiceschanged = null;
      window.speechSynthesis.cancel();
    };
  }, [supported]);

  const speak = useCallback((text: string) => {
    if (!supported) return;
    generation.current += 1;
    window.speechSynthesis.cancel();
    queue.current = [text];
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
    queue.current = [];
    speaking.current = false;
    startScheduled.current = false;
    setIsSpeaking(false);
    window.speechSynthesis.cancel();
  }, []);

  return { speak, enqueue, stop, warmup, isSpeaking, supported };
}
