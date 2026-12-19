import assert from "node:assert/strict";
import { mkdtemp, readFile, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import path from "node:path";

// HOME isolata prima dell'import: il log del tetto va in una cartella temporanea, mai in ~/.local/state.
const casa = await mkdtemp(path.join(tmpdir(), "pk-tetto-test-"));
process.env.HOME = casa;
const tetto = await import("./pk-tetto-rimbalzi.js");

const base = { agentId: "a1", issueId: "i1", reason: "issue_monitor_due", actor: "system", invocationSource: "automation", conteggio: 8, soglia: 8 };
const cases = [
  ["sotto soglia non scarta", { ...base, conteggio: 7 }, false],
  ["a soglia scarta", base, true],
  ["sopra soglia scarta", { ...base, conteggio: 20 }, true],
  ["reason assignment (persona) non scarta", { ...base, reason: "assignment", conteggio: 20 }, false],
  ["reason issue_commented (persona) non scarta", { ...base, reason: "issue_commented", conteggio: 20 }, false],
  ["actor user non scarta", { ...base, actor: "user", conteggio: 20 }, false],
  ["non automation non scarta", { ...base, invocationSource: "on_demand", conteggio: 20 }, false],
  ["senza issue non scarta", { ...base, issueId: null, conteggio: 20 }, false],
  ["errore: fatti null, fail-open", null, false],
  ["errore: conteggio non numerico, fail-open", { ...base, conteggio: "abc" }, false],
];
for (const [name, input, expected] of cases) {
  assert.equal(tetto.pkDecidiTetto(input).scarta, expected, name);
  console.log("ok", name);
}

assert.equal(tetto.pkScartaSeModo("0", { scarta: true }), false);
assert.equal(tetto.pkScartaSeModo("ombra", { scarta: true }), false);
assert.equal(tetto.pkScartaSeModo("1", { scarta: true }), true);
assert.equal(tetto.pkScartaSeModo("1", { scarta: false }), false);
console.log("ok: modo 0 e ombra non scartano, 1 scarta");

delete process.env.PK_WAKE_TETTO;
assert.equal(tetto.pkTettoModo(), "0");
process.env.PK_WAKE_TETTO = "ombra"; assert.equal(tetto.pkTettoModo(), "ombra");
process.env.PK_WAKE_TETTO = "1"; assert.equal(tetto.pkTettoModo(), "1");
process.env.PK_WAKE_TETTO = "yes"; assert.equal(tetto.pkTettoModo(), "0");
delete process.env.PK_WAKE_TETTO_MAX; assert.equal(tetto.pkTettoMax(), 8);
process.env.PK_WAKE_TETTO_MAX = "3"; assert.equal(tetto.pkTettoMax(), 3);
process.env.PK_WAKE_TETTO_MAX = "abc"; assert.equal(tetto.pkTettoMax(), 8);
process.env.PK_WAKE_TETTO_MAX = "0"; assert.equal(tetto.pkTettoMax(), 8);
delete process.env.PK_WAKE_TETTO_MAX;
console.log("ok: modo e soglia da env, valori invalidi ricadono sul default");

tetto.pkTettoSegnaScartato("r1", 1000);
assert.equal(tetto.pkTettoGiaScartato("r1", 1000 + 59000), true);
assert.equal(tetto.pkTettoGiaScartato("r1", 1000 + 61000), false);
console.log("ok: anti-doppia-cancellazione 60 s");

await tetto.pkRegistraTetto({ modo: "ombra", agentId: "a1", issueId: "i1", reason: "issue_monitor_due", runId: "r1", conteggio: 8, soglia: 8, scartato: false });
await tetto.pkRegistraTetto({ modo: "ombra", agentId: "a1", issueId: "i1", reason: "issue_monitor_due", runId: "r1", conteggio: 8, soglia: 8, scartato: false });
await tetto.pkRegistraTetto(null);
const righe = (await readFile(path.join(casa, ".local/state/pk/tetto-rimbalzi.jsonl"), "utf-8")).trim().split("\n");
assert.equal(righe.length, 1, "stessa decisione non riscritta, record nullo ignorato");
const rec = JSON.parse(righe[0]);
for (const campo of ["at", "modo", "agentId", "issueId", "reason", "runId", "conteggio", "soglia", "scartato"]) assert.ok(campo in rec, campo);
console.log("ok: log JSONL con campi attesi, dedupe e fail-open");

await rm(casa, { recursive: true, force: true });
console.log("TUTTI I TEST PASSATI");
