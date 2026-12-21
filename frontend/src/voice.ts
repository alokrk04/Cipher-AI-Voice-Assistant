// Only final transcripts can produce actions. A partial match is for feedback only.
export type VoiceMode = "off" | "wake" | "command" | "approval" | "stop";
export type VoiceAction =
  | { type: "ignore" | "wake" | "mute" | "stop" | "cancel" | "retry" }
  | { type: "approve"; code: string }
  | { type: "command"; text: string };

const WAKE = /^(?:(?:hey|hi|hello|ok|okay)[\s,.:!?-]+)?(?:c[iy]ph?er|[cs][iy]fer|s[iy]pher)\b[\s,:.!?-]*/i;

// null means background speech. An empty string means the name alone.
export function wakeRequest(raw: string): string | null {
  const text = raw.trim();
  const prefix = WAKE.exec(text);
  return prefix ? text.slice(prefix[0].length) : null;
}
const ONES = "zero one two three four five six seven eight nine".split(" ");
const TEENS = "ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split(" ");
const TENS = "twenty thirty forty fifty sixty seventy eighty ninety".split(" ");

function matchesCode(value: string, code: string): boolean {
  if (!/^[1-9]\d$/.test(code)) return false;
  const [a, b] = code.split("").map(Number);
  const words = a === 1 ? TEENS[b] : TENS[a - 2] + (b ? " " + ONES[b] : "");
  return [code, words, ONES[a] + " " + ONES[b], a + " " + b].includes(value);
}

export function parseVoice(raw: string, mode: VoiceMode, code = ""): VoiceAction {
  const ignored = { type: "ignore" } as const;
  if (mode === "off") return ignored;
  const text = raw.trim().replace(/[.!?]+$/, "").replace(/\s+/g, " ");
  if (/^(?:stop listening|mute (?:my |the )?microphone)$/i.test(text) && mode !== "stop") return { type: "mute" };
  const afterWake = wakeRequest(text);
  const addressed = afterWake !== null;
  if ((mode === "wake" || mode === "stop") && !addressed) return ignored;
  const request = afterWake ?? text;
  const words = request.toLowerCase().replace(/[,\-]+/g, " ").replace(/\s+/g, " ").trim();
  if (/^(?:stop listening|mute (?:my |the )?(?:mic|microphone)|turn off hands free)$/.test(words)) {
    return { type: "mute" };
  }
  if (mode === "stop") {
    return /^(stop|stop talking|stop speaking|quiet|be quiet|silence)$/.test(words) ? { type: "stop" } : ignored;
  }
  if (/^(cancel|never mind|nevermind|go to standby|stand by|standby)$/.test(words)) {
    return { type: "cancel" };
  }
  if (mode === "approval") {
    if (words === "no" || words === "no thanks") return { type: "cancel" };
    if (words.startsWith("confirm ") && matchesCode(words.slice(8), code)) {
      return { type: "approve", code };
    }
    // Never treat a correction, background speech or a bare yes as a new request.
    return /^(?:confirm|yes|repeat)\b/.test(words) ? { type: "retry" } : ignored;
  }
  if (addressed && !request) return { type: "wake" };
  if ((addressed || mode === "command") && /^(?:wake up|are you (?:there|listening|awake)|can you hear me|listen)$/.test(words)) {
    return { type: "wake" };
  }
  if (!request) return ignored;
  if (/^(?:confirm|approve)\b/.test(words)) return ignored;
  return { type: "command", text: request };
}
