import assert from "node:assert/strict";
import { pkDecidiFiltro, pkFiltroModo, pkFiltroReasons } from "./pk-filtro-risvegli.js";
const base = { reason: "issue_monitor_due", reasons: pkFiltroReasons(), actor: "system", invocationSource: "automation", issueId: "i1", ultimoRunFinito: "2026-12-14T10:00:00Z", commentiNuovi: 0, ticketAggiornatoAt: "2026-12-14T09:00:00Z" };
const cases = [
  ["scarta: nessuna novita", base, true],
  ["utente: passa", { ...base, actor: "user" }, false],
  ["non automation: passa", { ...base, invocationSource: "on_demand" }, false],
  ["senza issue: passa", { ...base, issueId: null }, false],
  ["reason fuori lista: passa", { ...base, reason: "issue_commented" }, false],
  ["nessun run precedente: passa", { ...base, ultimoRunFinito: null }, false],
  ["commento nuovo: passa", { ...base, commentiNuovi: 1 }, false],
  ["ticket aggiornato dopo: passa", { ...base, ticketAggiornatoAt: "2026-12-14T11:00:00Z" }, false],
  ["aggiornamento dentro la grazia: scarta", { ...base, ticketAggiornatoAt: "2026-12-14T10:00:05Z" }, true],
];
for (const [name, input, expected] of cases) {
  assert.equal(pkDecidiFiltro(input).scarta, expected, name);
  console.log("ok", name);
}
assert.equal(pkDecidiFiltro({ ...base, reason: "issue_blockers_resolved", reasons: new Set(["issue_blockers_resolved"]) }).scarta, false);
console.log("ok: reason mai-filtrato esclusa anche da env");
process.env.PK_WAKE_FILTRO = "ombra"; assert.equal(pkFiltroModo(), "ombra");
process.env.PK_WAKE_FILTRO = "1"; assert.equal(pkFiltroModo(), "1");
delete process.env.PK_WAKE_FILTRO; assert.equal(pkFiltroModo(), "0");
process.env.PK_WAKE_FILTRO_REASON = "issue_monitor_due, assignment"; assert.deepEqual([...pkFiltroReasons()], ["issue_monitor_due", "assignment"]);
console.log("ok: modo spento/ombra/1 e lista reason da env");
