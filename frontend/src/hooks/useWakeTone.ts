import { useCallback, useEffect, useRef } from "react";

// Unlock during the user's click. A short local tone doesn't occupy the speech
// queue or require suspending recognition while the user keeps talking.
export function useWakeTone(enabled: boolean) {
  const audio = useRef<AudioContext | null>(null);

  const prepare = useCallback(() => {
    if (!window.AudioContext) return;
    try {
      const ctx = audio.current ??= new AudioContext({ latencyHint: "interactive" });
      if (ctx.state !== "running") void ctx.resume().catch(() => {});
    } catch { /* Visual feedback remains available. */ }
  }, []);

  const play = useCallback(() => {
    const ctx = audio.current;
    if (!ctx || ctx.state === "closed") return;
    if (ctx.state !== "running") void ctx.resume().catch(() => {});
    const note = ctx.createOscillator();
    const volume = ctx.createGain();
    const t = ctx.currentTime;
    note.frequency.setValueAtTime(660, t);
    note.frequency.exponentialRampToValueAtTime(990, t + 0.075);
    volume.gain.setValueAtTime(0, t);
    volume.gain.linearRampToValueAtTime(0.055, t + 0.008);
    volume.gain.exponentialRampToValueAtTime(0.0001, t + 0.085);
    note.connect(volume).connect(ctx.destination);
    note.onended = () => { note.disconnect(); volume.disconnect(); };
    note.start(t);
    note.stop(t + 0.09);
  }, []);

  useEffect(() => {
    if (!enabled) return;
    return () => {
      const ctx = audio.current;
      audio.current = null;
      if (ctx) void ctx.close().catch(() => {});
    };
  }, [enabled]);
  return { prepare, play };
}
