// Environment probe for the antigravity_local adapter.
// Checks that the `agy` binary resolves and that a hello probe succeeds (OAuth session alive).

import { execFile } from "node:child_process";
import os from "node:os";
import { promisify } from "node:util";
import {
  AGY_COMMAND,
  errorText,
  isAgyAuthError,
  isAgySuccess,
  parseAgyStreamJson,
} from "./parse.js";

const execFileAsync = promisify(execFile);
const BINARY_TIMEOUT_MS = 10_000;
const PROBE_TIMEOUT_MS = 60_000;
const KILL_SIGNAL = "SIGKILL";
const MAX_BUFFER_BYTES = 8 * 1024 * 1024;
const PROBE_PROMPT = "Respond with hello.";
const LOGIN_HINT = "Run `agy` once in a terminal and complete the Google login";

async function runAgy(args, { timeoutMs, cwd }) {
  try {
    const { stdout, stderr } = await execFileAsync(AGY_COMMAND, args, {
      encoding: "utf8",
      timeout: timeoutMs,
      killSignal: KILL_SIGNAL,
      maxBuffer: MAX_BUFFER_BYTES,
      stdio: ["ignore", "pipe", "pipe"],
      cwd,
    });
    return { exitCode: 0, signal: null, timedOut: false, stdout, stderr, error: null };
  } catch (err) {
    return {
      exitCode: typeof err.code === "number" ? err.code : null,
      signal: err.signal ?? null,
      timedOut: err.killed === true && err.signal === KILL_SIGNAL,
      stdout: err.stdout ?? "",
      stderr: err.stderr ?? "",
      error: err,
    };
  }
}

async function checkBinary() {
  const result = await runAgy(["--version"], { timeoutMs: BINARY_TIMEOUT_MS });
  if (result.error) {
    return {
      code: "agy_binary_missing",
      level: "error",
      message: `"${AGY_COMMAND}" is not resolvable or failed to run: ${result.error.message}`,
      hint: "Install the Antigravity CLI and make sure `agy` is on PATH (e.g. ~/.local/bin).",
    };
  }
  return {
    code: "agy_binary_ok",
    level: "info",
    message: `agy version: ${result.stdout.trim() || "unknown"}`,
  };
}

async function checkHelloProbe() {
  const result = await runAgy([`--print=${PROBE_PROMPT}`, "--output-format", "json"], {
    timeoutMs: PROBE_TIMEOUT_MS,
    cwd: os.tmpdir(),
  });
  const proc = {
    exitCode: result.exitCode,
    signal: result.signal,
    timedOut: result.timedOut,
    stdout: result.stdout,
    stderr: result.stderr,
  };
  const parsed = parseAgyStreamJson(proc.stdout);

  if (isAgySuccess(parsed, proc)) {
    return { code: "agy_probe_ok", level: "info", message: "Hello probe succeeded" };
  }
  if (proc.timedOut) {
    return {
      code: "agy_probe_timeout",
      level: "error",
      message: `Hello probe timed out after ${PROBE_TIMEOUT_MS / 1000}s`,
      hint: LOGIN_HINT,
    };
  }
  if (isAgyAuthError(errorText(proc, parsed))) {
    return { code: "agy_auth_required", level: "error", message: "agy is not authenticated", hint: LOGIN_HINT };
  }
  const firstStderrLine = proc.stderr.trim().split("\n")[0];
  return {
    code: "agy_probe_failed",
    level: "error",
    message: parsed.errorMessage || firstStderrLine || `agy exited with code ${proc.exitCode ?? "none"}`,
    hint: `Re-run \`agy --print=${PROBE_PROMPT}\` --output-format json manually to see the full error.`,
  };
}

export async function testEnvironment({ config = {} } = {}) {
  void config;
  const checks = [];
  const binaryCheck = await checkBinary();
  checks.push(binaryCheck);
  if (binaryCheck.level !== "error") {
    checks.push(await checkHelloProbe());
  }

  const hasError = checks.some((check) => check.level === "error");
  return {
    adapterType: "antigravity_local",
    status: hasError ? "fail" : "pass",
    checks,
    testedAt: new Date().toISOString(),
  };
}
