// Paperclip external adapter: Google Antigravity CLI (`agy`) run locally with the user's OAuth session.

import { execute } from "./execute.js";
import { testEnvironment } from "./test-env.js";
import { DEFAULT_AGY_MODEL } from "./parse.js";

export const type = "antigravity_local";
export const label = "Antigravity CLI (Gemini subscription)";

export const models = [
  { id: "gemini-4-hydrogen-low", label: "Gemini 4 Hydrogen (Low)" },
  { id: "gemini-4-hydrogen-medium", label: "Gemini 4 Hydrogen (Medium)" },
  { id: "gemini-4-hydrogen-high", label: "Gemini 4 Hydrogen (High)" },
  { id: "gemini-4-hydrogen-xhigh", label: "Gemini 4 Hydrogen (XHigh)" },
];

// Session codec without the acpx fallback: a session is only resumable when it
// carries an agy conversation id.
export const sessionCodec = {
  deserialize(raw) {
    if (typeof raw !== "object" || raw === null || Array.isArray(raw)) return null;
    const readString = (value) => (typeof value === "string" && value.trim().length > 0 ? value.trim() : null);
    const sessionId = readString(raw.sessionId) ?? readString(raw.session_id);
    if (!sessionId) return null;
    const cwd = readString(raw.cwd);
    return cwd ? { sessionId, cwd } : { sessionId };
  },
  serialize(params) {
    if (!params || typeof params !== "object") return null;
    const sessionId = typeof params.sessionId === "string" ? params.sessionId.trim() : "";
    if (!sessionId) return null;
    return typeof params.cwd === "string" && params.cwd.length > 0
      ? { sessionId, cwd: params.cwd }
      : { sessionId };
  },
  getDisplayId(params) {
    return typeof params?.sessionId === "string" ? params.sessionId : null;
  },
};

export const agentConfigurationDoc = `# Antigravity CLI (antigravity_local)

Runs \`agy --print=<prompt> --output-format stream-json --dangerously-skip-permissions\` locally.
Requires the \`agy\` binary on PATH and a completed Google OAuth login (run \`agy\` once in a terminal).

## Config fields

- \`model\` (string, default \`${DEFAULT_AGY_MODEL}\`): one of ${models.map((entry) => `\`${entry.id}\``).join(", ")}. Passed as \`--model\`.
- \`effort\` (string, optional): passed as \`--effort\`.
- \`cwd\` (string): working directory for the run. Used when no Paperclip workspace is assigned.
- \`timeoutSec\` (number, default 1800): kill the run after N seconds; 0 means no timeout.
- \`graceSec\` (number, default 20): grace period before SIGKILL after timeout.
- \`env\` (object): extra string environment variables for the child process.
- \`extraArgs\` (string[]): extra arguments appended to the agy command line.
- \`instructionsFilePath\` (string): agent instructions file prepended to the prompt.
- \`promptTemplate\` (string): heartbeat prompt template.
- \`bootstrapPromptTemplate\` (string): prompt template used only on a fresh (non-resumed) session.

## Sessions

The agy \`conversation_id\` is stored as the session and resumed with \`--conversation\`.
If agy reports the conversation as missing, the run retries once with a fresh conversation.

## Billing

Reported as provider \`google\`, biller \`google\`, billing type \`subscription\`.
`;

export function createServerAdapter() {
  return {
    type,
    label,
    execute,
    testEnvironment,
    sessionCodec,
    models,
    supportsLocalAgentJwt: true,
    supportsInstructionsBundle: true,
    instructionsPathKey: "instructionsFilePath",
    agentConfigurationDoc,
  };
}
