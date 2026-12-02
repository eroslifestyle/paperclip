// Self-test for the antigravity_local adapter. Run: node smoke.mjs
// Unit asserts run first and do not call agy; the execute asserts consume subscription quota.
import { mkdir, readFile } from "node:fs/promises";
import { createServerAdapter } from "./index.js";
import { isAgyAuthError, isAgySuccess, parseAgyStreamJson } from "./parse.js";

const SAMPLE_PATH = "/tmp/agy-sample/stream.jsonl";
const SMOKE_CWD = "/tmp/agy-smoke";
const DASH_PROMPT_TEMPLATE = "---\nRispondi solo: OK\n";

function assert(condition, message) {
  if (!condition) {
    throw new Error(`ASSERT FAILED: ${message}`);
  }
  console.log(`ok - ${message}`);
}

// Pure unit asserts: no agy call.
assert(isAgyAuthError("Error: authentication failed or timed out") === true, "auth regex matches 'authentication failed'");
assert(isAgyAuthError("Please login to the dashboard page in the app") === false, "auth regex ignores bare 'login' wording");
assert(isAgySuccess({ status: "SUCCESS" }, { exitCode: null, timedOut: false }) === false, "isAgySuccess is false when exitCode is null");

const adapter = createServerAdapter();
assert(adapter.type === "antigravity_local", "adapter type is antigravity_local");

const sample = await readFile(SAMPLE_PATH, "utf8");
const parsed = parseAgyStreamJson(sample);
assert(typeof parsed.sessionId === "string" && parsed.sessionId.length > 0, "sample sessionId is non-empty");
assert(parsed.status === "SUCCESS", "sample status is SUCCESS");
assert(parsed.response.trim() === "FATTO", "sample response trimmed equals FATTO");
assert(parsed.usage.inputTokens === 18396, "sample usage.inputTokens is 18396");

await mkdir(SMOKE_CWD, { recursive: true });

const makeCtx = (runtime, { config = {}, onMeta = async () => {} } = {}) => ({
  runId: "smoke-1",
  agent: { id: "a1", companyId: "c1", name: "smoke" },
  runtime,
  config: { model: "gemini-4-hydrogen-low", cwd: SMOKE_CWD, ...config },
  context: {},
  onLog: async (stream, text) => process.stderr.write(text),
  onMeta,
  onSpawn: async () => {},
  authToken: undefined,
});

// Dash-leading prompt: must reach agy intact through --print=<prompt>.
let renderedPrompt = "";
const first = await adapter.execute(
  makeCtx(
    { sessionId: null, sessionParams: null },
    {
      config: { promptTemplate: DASH_PROMPT_TEMPLATE },
      onMeta: async (meta) => {
        renderedPrompt = meta.prompt;
      },
    },
  ),
);
process.stdout.write(`first result: exitCode=${first.exitCode} errorMessage=${JSON.stringify(first.errorMessage)} sessionId=${first.sessionParams?.sessionId}\n`);
assert(renderedPrompt.includes("---\nRispondi solo: OK"), "first prompt carries the dash-leading template");
assert(first.exitCode === 0, "first execute exitCode is 0");
assert(first.errorMessage === null, "first execute errorMessage is null");
assert(typeof first.sessionParams?.sessionId === "string" && first.sessionParams.sessionId.length > 0, "first execute sessionParams.sessionId is non-empty");

const second = await adapter.execute(makeCtx({ sessionId: first.sessionParams.sessionId, sessionParams: first.sessionParams }));
process.stdout.write(`second result: exitCode=${second.exitCode} errorMessage=${JSON.stringify(second.errorMessage)} sessionId=${second.sessionParams?.sessionId}\n`);
assert(second.sessionParams?.sessionId === first.sessionParams.sessionId, "resume returns the same sessionId");

console.log("SMOKE PASS");
