import { defineConfig } from "@playwright/test";
import { existsSync } from "node:fs";

const baseURL = "http://127.0.0.1:18765";
const venv = process.platform === "win32" ? "../backend/.venv/Scripts/python.exe" : "../backend/.venv/bin/python";

export default defineConfig({
  testDir: "./tests",
  workers: 1,
  use: { baseURL, channel: process.env.CIPHER_TEST_BROWSER || "chrome" },
  webServer: {
    command: (existsSync(venv) ? venv : "python") + " tests/server.py",
    url: baseURL + "/index.html",
    reuseExistingServer: false,
  },
});
