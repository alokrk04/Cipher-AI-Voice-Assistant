import { test, expect, type Page } from "@playwright/test";
import { parseVoice } from "../src/voice";

test("only addressed requests and exact approvals pass", () => {
  for (const words of ["Open Safari", "They said hey Cipher open Safari", "Ciphertext"]) {
    expect(parseVoice(words, "wake").type).toBe("ignore");
  }
  expect(parseVoice("Hey, Cypher! Open Safari.", "wake")).toEqual({ type: "command", text: "Open Safari" });
  expect(parseVoice("hey cipher cancel task two", "wake").type).toBe("command");
  expect(parseVoice("Hey Cipher, stop", "stop").type).toBe("stop");
  expect(parseVoice("Hey Cipher, open mail", "stop").type).toBe("ignore");
  expect(parseVoice("Hey Cipher, confirm 42", "wake").type).toBe("ignore");
  for (const words of ["yes", "confirm", "confirm 4", "confirm 24", "please confirm 42", "confirm 42 and open mail"]) {
    expect(parseVoice(words, "approval", "42").type).not.toBe("approve");
  }
  for (const words of ["Confirm 42.", "Hey Cipher, confirm forty-two", "confirm four two", "confirm 4 2"]) {
    expect(parseVoice(words, "approval", "42")).toEqual({ type: "approve", code: "42" });
  }
});

async function start(page: Page) {
  await page.addInitScript(() => {
    const w = window as any;
    class Recognition {
      results: any[] = [];
      onstart?: () => void;
      start() { w.mic = this; this.onstart?.(); }
      abort() { if (w.mic === this) w.mic = undefined; }
    }
    w.SpeechRecognition = Recognition;
    w.cues = [];
    const startNote = OscillatorNode.prototype.start;
    OscillatorNode.prototype.start = function (at) {
      w.cues.push(performance.now());
      return startNote.call(this, at);
    };
    w.requests = [];
    const send = WebSocket.prototype.send;
    WebSocket.prototype.send = function (data) {
      w.socket = this;
      if (typeof data === "string" && JSON.parse(data).type === "transcript") {
        w.requests.push({ text: JSON.parse(data).text, at: performance.now() });
      }
      return send.call(this, data);
    };
    w.heard = [];
    w.push = (text: string, final = true) => {
      const mic = w.mic;
      const result = Object.assign([{ transcript: text }], { isFinal: final });
      mic.onresult({ resultIndex: mic.results.length, results: [...mic.results, result] });
      if (final) mic.results.push(result);
    };
    Object.defineProperty(window, "speechSynthesis", { value: {
      getVoices: () => [], resume() {}, cancel() { w.utterance = null; },
      speak(item: SpeechSynthesisUtterance) {
        w.utterance = item;
        w.heard.push(item.text);
        if (!w.hold) setTimeout(() => {
          if (w.utterance === item) item.onend?.(new Event("end") as SpeechSynthesisEvent);
        }, 70);
      },
    }});
  });
  await page.goto("/index.html");
  await page.getByRole("button", { name: "Enable hands-free" }).click();
  await expect(page.getByRole("status")).toContainText("Ready");
}

async function say(page: Page, text: string) {
  await page.waitForFunction(() => (window as any).mic?.onresult);
  await page.evaluate((s) => (window as any).push(s), text);
}

test("wake, approval, cancellation, and return to standby without a click", async ({ page }) => {
  await start(page);
  const status = page.getByRole("status");
  await say(page, "run command date");
  await page.waitForTimeout(500);
  await expect(page.locator(".user")).toHaveCount(0);
  await page.evaluate(() => (window as any).push("Hey Cipher run command date", false));
  await expect(status).toHaveText("Listening");
  await expect(page.locator(".user:not(.interim)")).toHaveCount(0);
  await expect(page.locator(".confirmation-panel")).toHaveCount(0);
  await say(page, "Hey Cipher");
  await expect(status).toHaveText("Listening");
  await say(page, "run command uptime");
  await expect(status).toHaveText("Awaiting approval");
  const code = (await page.locator(".confirmation-panel b").innerText()).match(/\d+/)![0];
  await say(page, "confirm 00");
  await expect.poll(() => page.evaluate(() => (window as any).heard.at(-1))).toContain("Say confirm followed");
  await expect(status).toHaveText("Awaiting approval");
  await say(page, "confirm " + code);
  await expect(page.getByText("Mock command finished.")).toBeVisible();
  await expect(status).toContainText("Ready");
  await say(page, "hey cipher run command date");
  await expect(status).toHaveText("Awaiting approval");
  await say(page, "cancel");
  await expect(page.getByText("Action cancelled.")).toBeVisible();
  await expect(page.getByText("Mock command finished.")).toHaveCount(1);
  await expect(status).toContainText("Ready");
  await say(page, "Hey Cipher, stop listening");
  await expect(status).toHaveText("Voice off");
  await expect.poll(() => page.evaluate(() => !!(window as any).mic)).toBe(false);
});

test("a timer fires once, speaks and clears its agenda entry", async ({ page }) => {
  await start(page);
  await say(page, "Hey Cipher, set a timer for three seconds");
  await expect(page.locator(".agenda")).toContainText("Timer");
  await expect(page.locator(".reminder")).toContainText("Time's up", { timeout: 7000 });
  await expect(page.locator(".agenda")).toHaveCount(0);
  await expect(page.getByRole("status")).toContainText("Ready");
  await expect.poll(() => page.evaluate(() => (window as any).heard.filter((s: string) => s.includes("Time's up")).length)).toBe(1);
});

test("a stale mic cannot execute commands during playback, and voice can stop speech", async ({ page }) => {
  await start(page);
  await page.evaluate(() => {
    const w = window as any;
    w.hold = true;
    w.oldResult = w.mic.onresult;
  });
  await say(page, "Hey Cipher what time is it?");
  await expect(page.getByRole("status")).toHaveText("Speaking");
  await page.evaluate(() => (window as any).oldResult({ results: [{ 0: { transcript: "Hey Cipher run command date" }, isFinal: true }] }));
  await say(page, "Hey Cipher run command uptime");
  await page.waitForTimeout(500);
  await expect(page.locator(".user")).toHaveCount(1);
  await say(page, "Hey Cipher stop");
  await expect(page.getByRole("status")).toContainText("Ready");
});

test("unanswered alerts survive a reload, and an expired recognition session restarts", async ({page}) => {
  await start(page);
  await page.evaluate(() => {
    const w = window as any;
    w.previousMic = w.mic;
    w.mic.onerror({ error: "no-speech" });
    w.mic.onend();
  });
  await page.waitForFunction(() => (window as any).mic !== (window as any).previousMic);
  await say(page, "Hey Cipher, remind me to call Sam in three seconds");
  await expect(page.locator(".agenda")).toContainText("call Sam");
  await page.reload();
  await page.waitForTimeout(3300);
  await page.getByRole("button", {name: "Enable hands-free"}).click();
  await expect(page.locator(".reminder")).toContainText("call Sam");
  await expect(page.getByRole("status")).toContainText("Ready");
  await page.reload();
  await page.getByRole("button", {name: "Use keyboard only"}).click();
  await expect(page.getByRole("status")).toHaveText("Voice off");
  await page.getByRole("textbox").fill("list my tasks");
  await page.getByRole("button", {name: "Send"}).click();
  await expect(page.locator(".assistant")).toContainText("no scheduled");
  expect(await page.evaluate(() => !!(window as any).mic)).toBe(false);
});

test("voice cancellation removes a scheduled task only after approval", async ({page}) => {
  await page.setViewportSize({width: 390, height: 740});
  await start(page);
  await say(page, "Hey Cipher remind me to buy bread tomorrow at 8 AM");
  await expect(page.locator(".agenda")).toContainText("buy bread");
  await expect(page.getByRole("status")).toContainText("Ready");
  await say(page, "Hey Cipher cancel task buy bread");
  await expect(page.getByRole("status")).toHaveText("Awaiting approval");
  await expect(page.locator(".agenda")).toContainText("buy bread");
  await expect(page.getByRole("button", {name: "Confirm"})).toBeInViewport();
  const code = (await page.locator(".confirmation-panel b").innerText()).match(/\d+/)![0];
  await say(page, "confirm " + code);
  await expect(page.locator(".assistant").last()).toContainText("Cancelled task");
  await expect(page.locator(".agenda")).toHaveCount(0);
});

test("the first partial wake plays one cue and the final goes straight to the socket", async ({ page }) => {
  await start(page);
  const cue = await page.evaluate(() => {
    const w = window as any;
    w.firstMic = w.mic;
    const start = performance.now();
    w.push("Hey Ciper", false);
    w.push("Hey Ciper open", false);
    w.push("Hey Ciper open Calendar", false);
    return { elapsed: w.cues[0] - start, cues: w.cues.length, sent: w.requests.length };
  });
  expect(cue.cues).toBe(1);
  expect(cue.sent).toBe(0);
  expect(cue.elapsed).toBeLessThan(100);
  await expect(page.getByRole("status")).toHaveText("Listening");
  await expect(page.locator(".interim")).toContainText("open Calendar");
  const request = await page.evaluate(() => {
    const w = window as any;
    const start = performance.now();
    w.push("Hey Ciper open Calculator");
    return { sameMic: w.firstMic === w.mic, elapsed: w.requests[0]?.at - start,
      requests: w.requests.map((r: any) => r.text), cues: w.cues.length };
  });
  expect(request.sameMic).toBe(true);
  expect(request.requests).toEqual(["open Calculator"]);
  expect(request.elapsed).toBeLessThan(100);
  expect(request.cues).toBe(1);
  console.log("Simulated browser event to cue (ms)", cue.elapsed, "final to send (ms)", request.elapsed);
  await expect(page.locator(".assistant")).toContainText("Mock desktop action.");
});

test("no mic reset or spoken acknowledgement between wake and follow-up", async ({ page }) => {
  await start(page);
  await page.evaluate(() => {
    const w = window as any;
    w.firstMic = w.mic;
    w.push("Hey Cipher");
  });
  await expect(page.getByRole("status")).toHaveText("Listening");
  expect(await page.evaluate(() => {
    const w = window as any;
    return w.firstMic === w.mic && !w.heard.some((text: string) => text.trim());
  })).toBe(true);
  await page.evaluate(() => {
    const w = window as any;
    w.push("open");
    w.push("Calculator");
  });
  await expect(page.locator(".user")).toHaveText("Youopen Calculator");
  await expect(page.locator(".assistant")).toContainText("Mock desktop action.");
});

test("a misheard interim wake cannot arm the next command", async ({ page }) => {
  await start(page);
  await page.evaluate(() => (window as any).push("Hey Cipher", false));
  await expect(page.getByRole("status")).toHaveText("Listening");
  await say(page, "They said something different");
  await expect(page.getByRole("status")).toContainText("Ready");
  await say(page, "open calculator");
  expect(await page.evaluate(() => (window as any).requests)).toEqual([]);
});

test("cancel and a fresh wake take priority over an unfinished command", async ({ page }) => {
  await start(page);
  await say(page, "Hey Cipher open");
  await say(page, "cancel");
  await expect.poll(() => page.evaluate(() => (window as any).heard.at(-1))).toBe("Standing by.");
  await expect(page.getByRole("status")).toContainText("Ready");
  await say(page, "Hey Cipher");
  await say(page, "Can you hear me?");
  await say(page, "open");
  await say(page, "Hey Cipher what time is it?");
  await expect(page.locator(".assistant")).toContainText("It's");
  expect(await page.evaluate(() => (window as any).requests.map((r: any) => r.text))).toEqual(["what time is it"]);
});

test("back-to-back finals dispatch once even before React can rerender", async ({ page }) => {
  await start(page);
  await page.evaluate(() => {
    const w = window as any;
    w.push("Hey Cipher, can you hear me?");
    w.push("What time is it?");
    w.push("open Safari");
  });
  await expect(page.locator(".assistant")).toContainText("It's");
  expect(await page.evaluate(() => (window as any).requests.map((r: any) => r.text))).toEqual(["What time is it"]);
});

test("a short mic restart preserves the wake window but a sleeping tab cannot extend it", async ({ page }) => {
  await start(page);
  await say(page, "Hey Cipher");
  await page.evaluate(() => {
    const w = window as any;
    w.firstMic = w.mic;
    w.mic.onend();
  });
  await page.waitForFunction(() => (window as any).firstMic !== (window as any).mic);
  await expect(page.getByRole("status")).toHaveText("Listening");
  await page.evaluate(() => {
    const now = Date.now;
    Date.now = () => now() + 12_001;
    (window as any).push("open Calculator");
    Date.now = now;
  });
  await expect(page.getByRole("status")).toContainText("Ready");
  expect(await page.evaluate(() => (window as any).requests)).toEqual([]);
});

test("reconnect returns to standby and does not reuse the previous wake", async ({ page }) => {
  await start(page);
  await say(page, "Hey Cipher");
  await expect(page.getByRole("status")).toHaveText("Listening");
  await page.evaluate(() => {
    const w = window as any;
    w.firstSocket = w.socket;
    w.firstSocket.close();
  });
  await page.waitForFunction(() => (window as any).firstSocket !== (window as any).socket);
  await expect(page.getByRole("status")).toContainText("Ready");
  await say(page, "Open Calculator");
  expect(await page.evaluate(() => (window as any).requests)).toEqual([]);
  await say(page, "Hey Cipher open Calculator");
  await expect(page.locator(".assistant")).toContainText("Mock desktop action.");
});
