// Local-only execute for the antigravity_local adapter.
// Prompt building and result shape follow adapter-gemini-local; remote targets, sandbox,
// ACP, skill injection and managed home are intentionally left out.

import fs from "node:fs/promises";
import path from "node:path";
import {
  DEFAULT_PAPERCLIP_AGENT_PROMPT_TEMPLATE,
  DEFAULT_PAPERCLIP_CONVERSATION_PROMPT_TEMPLATE,
  asNumber,
  asString,
  asStringArray,
  buildPaperclipEnv,
  ensureAbsoluteDirectory,
  ensurePathInEnv,
  hydrateFreshSessionHandoff,
  isPaperclipRecoveryWakePayload,
  joinPromptSections,
  parseObject,
  readPaperclipIssueWorkModeFromContext,
  renderTemplate,
  runChildProcess,
  sanitizeInheritedPaperclipEnv,
  selectInitialCommunicationGuidance,
  selectPaperclipPromptSections,
} from "@paperclipai/adapter-utils/server-utils";
import {
  AGY_COMMAND,
  DEFAULT_AGY_MODEL,
  errorText,
  isAgyAuthError,
  isAgyMissingConversation,
  isAgySuccess,
  parseAgyStreamJson,
} from "./parse.js";

const DEFAULT_TIMEOUT_SEC = 1800;
const DEFAULT_GRACE_SEC = 20;
const SUMMARY_MAX_CHARS = 4000;
const RESULT_JSON_MAX_CHARS = 64000;
const REDACTED_VALUE = "***";
const PROVIDER = "google";
const BILLING_TYPE = "subscription";
const PROMPT_FLAG = "--print=";
// Only these PAPERCLIP_* values are safe to show in run logs; everything else is redacted.
const UNREDACTED_ENV_KEYS = new Set([
  "PAPERCLIP_API_URL",
  "PAPERCLIP_RUN_ID",
  "PAPERCLIP_AGENT_ID",
  "PAPERCLIP_COMPANY_ID",
  "PAPERCLIP_TASK_ID",
]);

function renderPaperclipEnvNote(env) {
  const paperclipKeys = Object.keys(env)
    .filter((key) => key.startsWith("PAPERCLIP_"))
    .sort();
  if (paperclipKeys.length === 0) return "";
  return [
    "Paperclip runtime note:",
    `The following PAPERCLIP_* environment variables are available in this run: ${paperclipKeys.join(", ")}`,
    "Do not assume these variables are missing without checking your shell environment.",
    "",
    "",
  ].join("\n");
}

function renderApiAccessNote(env) {
  if (!env.PAPERCLIP_API_URL || !env.PAPERCLIP_API_KEY) return "";
  return [
    "Paperclip API access note:",
    "Use run_command with curl to make Paperclip API requests.",
    "GET example:",
    '  curl -s -H "Authorization: Bearer $PAPERCLIP_API_KEY" "$PAPERCLIP_API_URL/api/agents/me"',
    "POST/PATCH example:",
    `  curl -s -X POST -H "Authorization: Bearer $PAPERCLIP_API_KEY" -H 'Content-Type: application/json' -H "X-Paperclip-Run-Id: $PAPERCLIP_RUN_ID" -d '{...}' "$PAPERCLIP_API_URL/api/issues/$PAPERCLIP_TASK_ID/checkout"`,
    "When PAPERCLIP_TASK_ID is not set, substitute a real issue id from the current context; never send a placeholder like {id} in the URL.",
    "",
    "",
  ].join("\n");
}

function resolveRunCwd(config, context) {
  const workspace = parseObject(context.paperclipWorkspace);
  const workspaceCwd = asString(workspace.cwd, "");
  const workspaceSource = asString(workspace.source, "");
  const configuredCwd = asString(config.cwd, "");
  const useConfigured = workspaceSource === "agent_home" && configuredCwd.length > 0;
  const effective = useConfigured ? "" : workspaceCwd;
  return effective || configuredCwd || process.cwd();
}

function buildExtraEnv(config) {
  const raw = parseObject(config.env);
  const extra = {};
  for (const [key, value] of Object.entries(raw)) {
    if (typeof value === "string") extra[key] = value;
  }
  return extra;
}

// Logs only PAPERCLIP_* keys and keys from config.env; every value except the
// allowlisted identifiers is replaced by a placeholder.
function redactEnvForLog(env, config) {
  const configEnvKeys = new Set(Object.keys(buildExtraEnv(config)));
  const logged = {};
  for (const [key, value] of Object.entries(env)) {
    if (!key.startsWith("PAPERCLIP_") && !configEnvKeys.has(key)) continue;
    logged[key] = UNREDACTED_ENV_KEYS.has(key) ? value : REDACTED_VALUE;
  }
  return logged;
}

async function readInstructionsPrefix(instructionsFilePath, onLog) {
  if (!instructionsFilePath) return { prefix: "", dir: "" };
  const dir = `${path.dirname(instructionsFilePath)}/`;
  try {
    const contents = await fs.readFile(instructionsFilePath, "utf8");
    return {
      prefix:
        `${contents}\n\n` +
        `The above agent instructions were loaded from ${instructionsFilePath}. ` +
        `Resolve any relative file references from ${dir}.\n\n`,
      dir,
    };
  } catch (err) {
    const reason = err instanceof Error ? err.message : String(err);
    await onLog("stdout", `[paperclip] Warning: could not read agent instructions file "${instructionsFilePath}": ${reason}\n`);
    return { prefix: "", dir };
  }
}

function buildPromptSections({ resumed, context, templateData, promptTemplate, bootstrapPromptTemplate, env, instructionsPrefix }) {
  const renderedBootstrap =
    !resumed && bootstrapPromptTemplate.trim().length > 0
      ? renderTemplate(bootstrapPromptTemplate, templateData).trim()
      : "";
  const { taskContextNote, wakePrompt } = selectPaperclipPromptSections(context, {
    resumedSession: resumed,
    includeCommunicationGuidance: false,
  });
  const useResumeDelta = resumed && wakePrompt.length > 0;
  const renderedPrompt =
    useResumeDelta || isPaperclipRecoveryWakePayload(context.paperclipWake)
      ? ""
      : renderTemplate(promptTemplate, templateData);
  const sessionHandoffNote = asString(context.paperclipSessionHandoffMarkdown, "").trim();
  return joinPromptSections([
    instructionsPrefix,
    renderedBootstrap,
    wakePrompt,
    taskContextNote,
    sessionHandoffNote,
    renderPaperclipEnvNote(env),
    renderApiAccessNote(env),
    renderedPrompt,
  ]);
}

function buildRunEnv(ctx, config) {
  const { agent, runId, context, authToken } = ctx;
  const env = {
    ...sanitizeInheritedPaperclipEnv(process.env),
    ...buildPaperclipEnv(agent, ctx.agentIdentity),
    ...buildExtraEnv(config),
  };
  env.PAPERCLIP_RUN_ID = runId;
  const taskId = asString(context.taskId, "").trim() || asString(context.issueId, "").trim();
  if (taskId) env.PAPERCLIP_TASK_ID = taskId;
  const issueWorkMode = readPaperclipIssueWorkModeFromContext(context);
  if (issueWorkMode) env.PAPERCLIP_ISSUE_WORK_MODE = issueWorkMode;
  const wakeReason = asString(context.wakeReason, "").trim();
  if (wakeReason) env.PAPERCLIP_WAKE_REASON = wakeReason;
  if (authToken) env.PAPERCLIP_API_KEY = authToken;
  ensurePathInEnv(env);
  return env;
}

// The prompt is a single `--print=<prompt>` argv element, so a prompt that starts
// with "-" or "---" can never be parsed as a flag. Prompt is always args[0].
function buildArgs({ prompt, model, effort, extraArgs, conversationId }) {
  const args = [`${PROMPT_FLAG}${prompt}`, "--output-format", "stream-json", "--dangerously-skip-permissions"];
  if (model) args.push("--model", model);
  if (effort) args.push("--effort", effort);
  if (conversationId) args.push("--conversation", conversationId);
  if (extraArgs.length > 0) args.push(...extraArgs);
  return args;
}

function firstNonEmptyLine(text) {
  return String(text ?? "")
    .split(/\r?\n/)
    .map((line) => line.trim())
    .find((line) => line.length > 0) ?? "";
}

function tailChars(text) {
  return String(text ?? "").slice(-RESULT_JSON_MAX_CHARS);
}

function describeFailure(proc, parsed, timeoutSec) {
  if (proc.timedOut) return `Timed out after ${timeoutSec}s`;
  const signalNote = proc.signal ? ` (signal ${proc.signal})` : "";
  if (!parsed.resultEvent) {
    return `agy produced no result event (exit ${proc.exitCode ?? "none"}, signal ${proc.signal ?? "none"})`;
  }
  const reason =
    parsed.errorMessage || firstNonEmptyLine(proc.stderr) || `agy exited with code ${proc.exitCode ?? "none"}`;
  return `${reason}${signalNote}`;
}

// Quota Gemini/Antigravity ("Individual quota reached ... Resets in 110h8m21s."): restituire
// provider_quota attiva la pausa nativa di Paperclip fino al reset (12/12: 532 run fallite in loop).
function parseQuotaReset(text, nowMs) {
  const t = String(text ?? "");
  if (!/quota reached|RESOURCE_EXHAUSTED/i.test(t)) return null;
  const m = t.match(/Resets in\s+(?:(\d+)h)?\s*(?:(\d+)m)?\s*(?:(\d+)s)?/i);
  const sec = m ? Number(m[1] || 0) * 3600 + Number(m[2] || 0) * 60 + Number(m[3] || 0) : 0;
  return new Date(nowMs + (sec > 0 ? sec * 1000 : 3600_000) + 60_000).toISOString();
}

// Single result builder for success, failure and timeout paths.
// Auth detection runs only when the run did not succeed.
function buildRunResult({ proc, parsed, failureText, model, cwd, sessionUsedId, clearSession, timeoutSec }) {
  const success = isAgySuccess(parsed, proc);
  const authRequired = !success && isAgyAuthError(failureText);
  const quotaRetryAt = !success && !authRequired ? parseQuotaReset(failureText, Date.now()) : null;
  const resolvedSessionId = parsed.sessionId ?? (clearSession ? null : sessionUsedId);
  return {
    exitCode: proc.exitCode,
    signal: proc.signal,
    timedOut: proc.timedOut,
    usage: parsed.usage,
    provider: PROVIDER,
    biller: PROVIDER,
    billingType: BILLING_TYPE,
    model,
    clearSession,
    errorMessage: success ? null : describeFailure(proc, parsed, timeoutSec),
    errorCode: authRequired ? "agy_auth_required" : quotaRetryAt ? "provider_quota" : null,
    ...(quotaRetryAt ? { errorFamily: "provider_quota", retryNotBefore: quotaRetryAt } : {}),
    sessionId: resolvedSessionId,
    sessionParams: resolvedSessionId ? { sessionId: resolvedSessionId, cwd } : null,
    sessionDisplayId: resolvedSessionId,
    summary: parsed.response.trim().slice(-SUMMARY_MAX_CHARS) || null,
    resultJson: parsed.resultEvent ?? { stdout: tailChars(proc.stdout), stderr: tailChars(proc.stderr) },
  };
}

export async function execute(ctx) {
  const { runId, agent, runtime, config = {}, context = {}, onLog, onMeta, onSpawn } = ctx;
  const promptTemplate = asString(
    config.promptTemplate,
    context.conversationMode === true
      ? DEFAULT_PAPERCLIP_CONVERSATION_PROMPT_TEMPLATE
      : DEFAULT_PAPERCLIP_AGENT_PROMPT_TEMPLATE,
  );
  const bootstrapPromptTemplate = asString(config.bootstrapPromptTemplate, "");
  const model = asString(config.model, DEFAULT_AGY_MODEL).trim();
  const effort = asString(config.effort, "").trim();
  const extraArgs = asStringArray(config.extraArgs);
  const timeoutSec = asNumber(config.timeoutSec, DEFAULT_TIMEOUT_SEC);
  const graceSec = asNumber(config.graceSec, DEFAULT_GRACE_SEC);
  const cwd = resolveRunCwd(config, context);
  await ensureAbsoluteDirectory(cwd, { createIfMissing: true });

  const env = buildRunEnv(ctx, config);
  const instructionsFilePath = asString(config.instructionsFilePath, "").trim();
  const { prefix: instructionsPrefix } = await readInstructionsPrefix(instructionsFilePath, onLog);

  const runtimeSessionParams = parseObject(runtime?.sessionParams);
  const runtimeSessionId = asString(runtimeSessionParams.sessionId, asString(runtime?.sessionId, ""));
  const runtimeSessionCwd = asString(runtimeSessionParams.cwd, "");
  const canResume =
    runtimeSessionId.length > 0 &&
    (runtimeSessionCwd.length === 0 || path.resolve(runtimeSessionCwd) === path.resolve(cwd));
  if (runtimeSessionId && !canResume) {
    await onLog(
      "stdout",
      `[paperclip] agy session "${runtimeSessionId}" was saved for cwd "${runtimeSessionCwd}" and will not be resumed in "${cwd}".\n`,
    );
  }

  const templateData = {
    agentId: agent.id,
    companyId: agent.companyId,
    runId,
    company: { id: agent.companyId },
    agent,
    run: { id: runId, source: "on_demand" },
    context,
  };

  const runAttempt = async (conversationId) => {
    await hydrateFreshSessionHandoff(ctx, { resumedSession: Boolean(conversationId) });
    const basePrompt = buildPromptSections({
      resumed: Boolean(conversationId),
      context,
      templateData,
      promptTemplate,
      bootstrapPromptTemplate,
      env,
      instructionsPrefix,
    });
    const prompt = joinPromptSections([
      selectInitialCommunicationGuidance(context, { resumedSession: Boolean(conversationId) }),
      basePrompt,
    ]);
    const args = buildArgs({ prompt, model, effort, extraArgs, conversationId });

    if (onMeta) {
      await onMeta({
        adapterType: "antigravity_local",
        command: AGY_COMMAND,
        cwd,
        commandNotes: [
          "Prompt is passed to agy as a single --print=<prompt> argument for non-interactive execution.",
          "Added --dangerously-skip-permissions for unattended execution.",
        ],
        commandArgs: args.map((value, index) => (index === 0 ? `${PROMPT_FLAG}<prompt>` : value)),
        env: redactEnvForLog(env, config),
        prompt,
      });
    }

    const proc = await runChildProcess(runId, AGY_COMMAND, args, {
      cwd,
      env,
      timeoutSec,
      graceSec,
      onLog,
      onSpawn,
    });
    const parsed = parseAgyStreamJson(proc.stdout || "");
    // Computed once per attempt; auth and missing-conversation checks read only this.
    const failureText = errorText(proc, parsed);
    return { proc, parsed, failureText };
  };

  const sessionIdToResume = canResume ? runtimeSessionId : null;
  let attempt = await runAttempt(sessionIdToResume);
  let clearSession = false;

  let isMissingConversation = false;
  if (!isAgySuccess(attempt.parsed, attempt.proc)) {
    isMissingConversation =
      Boolean(sessionIdToResume) &&
      !attempt.proc.timedOut &&
      isAgyMissingConversation(attempt.failureText);
  }
  if (isMissingConversation) {
    await onLog("stdout", `[paperclip] agy conversation "${sessionIdToResume}" not found; retrying once with a fresh conversation.\n`);
    attempt = await runAttempt(null);
    clearSession = true;
  }

  return buildRunResult({
    proc: attempt.proc,
    parsed: attempt.parsed,
    failureText: attempt.failureText,
    model,
    cwd,
    sessionUsedId: clearSession ? null : sessionIdToResume,
    clearSession,
    timeoutSec,
  });
}
