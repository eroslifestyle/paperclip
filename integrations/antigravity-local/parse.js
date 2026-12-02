// Parser for `agy --print=<prompt> --output-format stream-json` output.
// Shared constants and pure parsing helpers; parseJson comes from adapter-utils.

import { parseJson } from "@paperclipai/adapter-utils/server-utils";

export const AGY_COMMAND = "agy";
export const DEFAULT_AGY_MODEL = "gemini-4-hydrogen-high";

// Matched only against stderr + parsed error message of a FAILED run, never against model output.
const AUTH_ERROR_PATTERN = /authentication (required|failed)|not (logged|signed) in|please (log|sign) in/i;
const MISSING_CONVERSATION_PATTERN = /conversation.*(not found|unknown|invalid)/i;

const toCount = (value) =>
  typeof value === "number" && Number.isFinite(value) && value >= 0 ? value : 0;

function parseJsonObject(line) {
  const value = parseJson(line);
  return value && typeof value === "object" && !Array.isArray(value) ? value : null;
}

function readUsage(usageRaw) {
  const usage = usageRaw && typeof usageRaw === "object" ? usageRaw : {};
  return {
    inputTokens: toCount(usage.input_tokens),
    outputTokens: toCount(usage.output_tokens) + toCount(usage.thinking_tokens),
    cachedInputTokens: toCount(usage.cache_read_tokens),
  };
}

function addUsage(target, delta) {
  target.inputTokens += delta.inputTokens;
  target.outputTokens += delta.outputTokens;
  target.cachedInputTokens += delta.cachedInputTokens;
}

export function parseAgyStreamJson(stdout) {
  let sessionId = null;
  let resultEvent = null;
  const usage = { inputTokens: 0, outputTokens: 0, cachedInputTokens: 0 };
  const lines = String(stdout ?? "").split(/\r?\n/);

  for (const rawLine of lines) {
    const line = rawLine.trim();
    if (!line) continue;
    const event = parseJsonObject(line);
    if (!event) continue;

    if (event.event === "init" && event.conversation_id) {
      sessionId = String(event.conversation_id);
      continue;
    }
    if (event.event === "result" && event.result && typeof event.result === "object") {
      resultEvent = event.result;
      if (resultEvent.conversation_id) sessionId = String(resultEvent.conversation_id);
      continue;
    }
    // `--output-format json` prints the result object bare, without the event wrapper.
    if (!event.event && typeof event.status === "string" && "conversation_id" in event) {
      resultEvent = event;
      sessionId = String(event.conversation_id);
    }
  }

  if (resultEvent?.usage) {
    addUsage(usage, readUsage(resultEvent.usage));
  }

  const status = resultEvent?.status ?? null;
  const response = typeof resultEvent?.response === "string" ? resultEvent.response : "";
  const errorMessage =
    status && status !== "SUCCESS" && typeof resultEvent?.error === "string"
      ? resultEvent.error
      : null;

  return {
    sessionId: sessionId && sessionId.length > 0 ? sessionId : null,
    resultEvent,
    status,
    response,
    errorMessage,
    usage,
  };
}

// Text scanned for auth / missing-conversation errors. Deliberately excludes stdout,
// because the model's own output may legitimately contain those words.
export function errorText(proc, parsed) {
  return `${proc.stderr ?? ""}\n${parsed.errorMessage ?? ""}`;
}

export function isAgySuccess(parsed, proc) {
  return parsed.status === "SUCCESS" && proc.exitCode === 0 && !proc.timedOut;
}

export function isAgyAuthError(text) {
  return AUTH_ERROR_PATTERN.test(String(text ?? ""));
}

export function isAgyMissingConversation(text) {
  return MISSING_CONVERSATION_PATTERN.test(String(text ?? ""));
}
