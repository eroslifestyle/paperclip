#!/usr/bin/env node
// Retention di heartbeat_run_events (Eros 2026-12-12): Paperclip non ha una retention nativa per
// questa tabella (1,2 GB, 770k righe dal 20/11). Si cancellano solo gli eventi oltre GIORNI giorni,
// mai i run (FK run_id NO ACTION) né run_usage_receipts (servono ai conteggi di spesa).
// Blocchi piccoli con pausa: il DB serve gli agenti anche di notte.
// Uso: node scripts/pulizia-eventi-run.mjs [--prova]
// Annullare: systemctl --user disable --now pk-pulizia-eventi-run.timer
import { createRequire } from "node:module";
import { homedir } from "node:os";

const require = createRequire(`${homedir()}/.paperclip/cli/current/package.json`);
const { Client } = require("pg");

const GIORNI = 14;
const BLOCCO = 20000;
const MAX_BLOCCHI = 60; // tetto per notte: 1,2 milioni di righe
const PAUSA_MS = 2000;
// DB incorporato di Paperclip: credenziali di default del pacchetto, solo su loopback
const URL = process.env.PAPERCLIP_DB_URL ?? "postgres://paperclip:paperclip@127.0.0.1:54329/paperclip";
const prova = process.argv.includes("--prova");

const client = new Client({ connectionString: URL });
await client.connect();
try {
  const vecchie = await client.query(
    "select count(*)::int as n from heartbeat_run_events where created_at < now() - make_interval(days => $1)",
    [GIORNI],
  );
  console.log(`eventi oltre ${GIORNI} giorni: ${vecchie.rows[0].n}${prova ? " (prova: nessuna cancellazione)" : ""}`);
  let totale = 0;
  for (let i = 0; !prova && i < MAX_BLOCCHI; i++) {
    const esito = await client.query(
      `delete from heartbeat_run_events where id in (
         select id from heartbeat_run_events where created_at < now() - make_interval(days => $1) limit $2)`,
      [GIORNI, BLOCCO],
    );
    totale += esito.rowCount;
    if (esito.rowCount < BLOCCO) break;
    await new Promise((r) => setTimeout(r, PAUSA_MS));
  }
  console.log(`cancellati: ${totale}`);
} finally {
  await client.end();
}
