// Test audit 16/12/2026: copre le correzioni A2, A5, A6, A8 sul file dist reale (nessuna scrittura nel log).
import assert from "node:assert/strict";
import { pkDecidiNessunaAzione, pkCommentoRichiedeAzione } from "/home/mrxxx/.paperclip/cli/installs/npm/2026.1202.0/node_modules/@paperclipai/server/dist/services/heartbeat/pk-filtro-risvegli.js";

const ORA = Date.now();
const RECENTE = new Date(ORA - 3600_000).toISOString();
const VECCHIO = new Date(ORA - 7 * 3600_000).toISOString();
const base = { reason: "issue_commented", actor: "system", esitoPrecedente: { scarta: true, motivo: "commento solo informativo" }, commentiUmaniDopo: 0, ultimoRunFinito: RECENTE, commentiUltimoRun: ["Nessuna azione: ticket in attesa"] };

const casi = [
  ["A2 utente non scartato", { ...base, actor: "user" }, null],
  ["A5 «Nessuna azione su soldi» non scarta", { ...base, commentiUltimoRun: ["Nessuna azione su soldi, invii o dati."] }, null],
  ["corpo «Nessuna azione: ticket in attesa» scarta", base, { scarta: true }],
  ["A6 monitor non scartato", { ...base, reason: "issue_monitor_due" }, null],
  ["A6 oltre 6 ore non scarta", { ...base, ultimoRunFinito: VECCHIO }, null],
];
for (const [nome, input, atteso] of casi) {
  const esito = pkDecidiNessunaAzione(input);
  if (atteso === null) assert.equal(esito, null, nome);
  else assert.equal(esito?.scarta, atteso.scarta, nome);
  console.log("ok", nome, JSON.stringify(esito));
}

assert.equal(pkCommentoRichiedeAzione("DIFETTO BLOCCANTE video"), true);
console.log("ok A8 DIFETTO BLOCCANTE riconosciuto");
assert.equal(pkCommentoRichiedeAzione("Sollecito da Segreteria: scaduto"), true);
console.log("ok A8 Sollecito riconosciuto");
