#!/usr/bin/env python3
"""Copia i run degli agenti Paperclip dal postgres locale a pk_agenti.run_log (pk-db).

Sorgente: postgres embedded di Paperclip, sola lettura (solo SELECT).
Destinazione: pk_agenti.run_log, scritta via esegui() del modulo CLI pk-agenti.

Schema scoperto (information_schema):
- heartbeat_runs.issue_id -> issues.identifier (ticket tipo KRE-123).
- heartbeat_runs.wakeup_request_id -> agent_wakeup_requests (source, reason, payload).
- parent_run: payload->>'commentId' -> issue_comments.created_by_run_id (colonna esistente,
  valorizzata su ~68800 commenti). Se manca, heartbeat_runs.retry_of_run_id. Altrimenti NULL.
- token/costo: SUM su cost_events per heartbeat_run_id (input_tokens, output_tokens,
  cached_input_tokens, cost_cents). Fallback su usage_json (inputTokens, outputTokens,
  cachedInputTokens, costUsd*100), chiavi verificate sui dati reali.
"""

import argparse
import importlib.machinery
import importlib.util
import json
import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone

MODULO_PK = "/mnt/nvme2/projects/Progetti/PaperClip/sviluppo/organizzazione-agenti/leobox/pk-agenti"
PSQL_BIN = "/opt/metasploit-framework/embedded/bin/psql"
PG_HOST = "127.0.0.1"
PG_PORT = "54329"
PG_USER = "paperclip"
PG_DB = "paperclip"
SECRET_BIN = "/home/mrxxx/.local/bin/secret"
SECRET_CHIAVE = "paperclip-sistema.PG_PASSWORD"
DIR_LAVORO = "/home/mrxxx"
WATERMARK_FILE = os.path.expanduser("~/.local/state/pk/runlog-ultimo")
FINESTRA_PRIMA_ESECUZIONE = timedelta(hours=48)
LIMITE_RUN = 2000
DIMENSIONE_LOTTO = 200
SEPARATORE = chr(31)
PROVA_MAX_CARATTERI = 4000
UTC = timezone.utc
FMT_DT_DB = "%Y-%m-%d %H:%M:%S"
FMT_TS_UPDATED = "%Y-%m-%dT%H:%M:%S.%f"
NUMERO_CAMPI_RIGA = 16
# Limiti VARCHAR di pk_agenti.run_log: oltre, MariaDB rifiuta l'INSERT in strict mode.
LIMITI_CAMPI = {"agente": 100, "ruolo": 100, "ticket": 20, "source": 60, "reason": 120, "stato": 30}


class ErroreRunlog(Exception):
    """Errore di lettura o di scrittura, riportato come JSON."""


def carica_modulo_pk():
    """Carica il modulo CLI pk-agenti senza estensione, senza eseguirne il main."""
    loader = importlib.machinery.SourceFileLoader("pk_agenti_cli", MODULO_PK)
    spec = importlib.util.spec_from_loader("pk_agenti_cli", loader)
    modulo = importlib.util.module_from_spec(spec)
    loader.exec_module(modulo)
    return modulo


def leggi_password_paperclip():
    """Password dal vault TPM2: solo in memoria, mai stampata o scritta."""
    esito = subprocess.run(
        [SECRET_BIN, "get", SECRET_CHIAVE],
        capture_output=True, text=True, timeout=20, check=False, cwd=DIR_LAVORO,
    )
    password = esito.stdout.strip()
    if esito.returncode != 0 or not password:
        raise ErroreRunlog("password paperclip non leggibile dal vault")
    return password


def hx(espressione):
    """Testo SQL come esadecimale UTF-8: nessun separatore o newline nell'output."""
    return f"encode(convert_to(coalesce(({espressione})::text,''),'UTF8'),'hex')"


def numero_usage(chiave):
    """Numero da usage_json, NULL se il valore non e' numerico."""
    return (
        f"(CASE WHEN hr.usage_json->>'{chiave}' ~ '^[0-9]+([.][0-9]+)?$' "
        f"THEN (hr.usage_json->>'{chiave}')::numeric END)"
    )


def sql_sorgente(watermark_iso):
    """SELECT di sola lettura: run aggiornati dopo il watermark, con ticket, parent e token."""
    return f"""
SELECT
 hr.id::text,
 hr.agent_id::text,
 {hx('a.name')},
 {hx('a.role')},
 {hx('i.identifier')},
 {hx('coalesce(w.source, hr.invocation_source)')},
 {hx('coalesce(w.reason, hr.trigger_detail)')},
 {hx('coalesce(pc.created_by_run_id::text, hr.retry_of_run_id::text)')},
 {hx('hr.status')},
 to_char(hr.started_at AT TIME ZONE 'UTC', 'YYYY-MM-DD HH24:MI:SS'),
 to_char(hr.finished_at AT TIME ZONE 'UTC', 'YYYY-MM-DD HH24:MI:SS'),
 to_char(hr.updated_at AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.US'),
 coalesce(NULLIF(ce.tin, 0), {numero_usage('inputTokens')}, 0)::bigint,
 coalesce(NULLIF(ce.tout, 0), {numero_usage('outputTokens')}, 0)::bigint,
 coalesce(NULLIF(ce.tcache, 0), {numero_usage('cachedInputTokens')}, 0)::bigint,
 coalesce(NULLIF(ce.cents, 0), {numero_usage('costUsd')} * 100, 0)::numeric
FROM heartbeat_runs hr
LEFT JOIN agents a ON a.id = hr.agent_id
LEFT JOIN issues i ON i.id = hr.issue_id
LEFT JOIN agent_wakeup_requests w ON w.id = hr.wakeup_request_id
LEFT JOIN LATERAL (
  SELECT ic.created_by_run_id FROM issue_comments ic
  WHERE ic.id::text = (w.payload->>'commentId') LIMIT 1
) pc ON true
LEFT JOIN LATERAL (
  SELECT sum(ce1.input_tokens) AS tin, sum(ce1.output_tokens) AS tout,
         sum(ce1.cached_input_tokens) AS tcache, sum(ce1.cost_cents) AS cents
  FROM cost_events ce1 WHERE ce1.heartbeat_run_id = hr.id
) ce ON true
WHERE hr.updated_at > '{watermark_iso}'::timestamptz
ORDER BY hr.updated_at ASC
LIMIT {LIMITE_RUN};
"""


def leggi_sorgente(watermark_iso):
    """Esegue la SELECT via psql; la password arriva solo nell'env del subprocess."""
    env = dict(os.environ)
    env["PGPASSWORD"] = leggi_password_paperclip()
    comando = [
        PSQL_BIN, "-X", "-h", PG_HOST, "-p", PG_PORT, "-U", PG_USER, "-d", PG_DB,
        "-tA", "-F", SEPARATORE, "-c", sql_sorgente(watermark_iso),
    ]
    try:
        esito = subprocess.run(
            comando, capture_output=True, text=True, env=env, cwd=DIR_LAVORO,
            timeout=120, check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as errore:
        raise ErroreRunlog(f"psql non eseguibile: {errore}") from errore
    if esito.returncode != 0:
        raise ErroreRunlog(f"psql: {esito.stderr.strip()[:300]}")
    return [riga.split(SEPARATORE) for riga in esito.stdout.splitlines() if riga]


def testo_da_hex(campo):
    """Campo hex del sorgente -> testo; vuoto -> None."""
    if not campo:
        return None
    return bytes.fromhex(campo).decode("utf-8")


def intero_o_zero(campo):
    return int(round(float(campo))) if campo else 0


def data_da_sorgente(campo, formato):
    return datetime.strptime(campo, formato) if campo else None


def tronca(valore, limite):
    """Tronca al limite VARCHAR della colonna di destinazione (reason 600 char vs 120)."""
    if valore is None or len(valore) <= limite:
        return valore
    return valore[:limite]


def record_da_riga(riga):
    """Trasforma una riga psql in dizionario pronto per la scrittura."""
    if len(riga) != NUMERO_CAMPI_RIGA:
        raise ErroreRunlog(f"riga sorgente con {len(riga)} campi, attesi {NUMERO_CAMPI_RIGA}")
    (run_id, agent_id, agente, ruolo, ticket, source, reason, parent,
     stato, iniziato, finito, updated, tin, tout, tcache, costo) = riga
    updated_dt = data_da_sorgente(updated, FMT_TS_UPDATED).replace(tzinfo=UTC)
    return {
        "run_id": run_id,
        "agent_id": agent_id,
        "agente": tronca(testo_da_hex(agente), LIMITI_CAMPI["agente"]),
        "ruolo": tronca(testo_da_hex(ruolo), LIMITI_CAMPI["ruolo"]),
        "ticket": tronca(testo_da_hex(ticket), LIMITI_CAMPI["ticket"]),
        "source": tronca(testo_da_hex(source), LIMITI_CAMPI["source"]),
        "reason": tronca(testo_da_hex(reason), LIMITI_CAMPI["reason"]),
        "parent_run": testo_da_hex(parent),
        "stato": tronca(testo_da_hex(stato), LIMITI_CAMPI["stato"]),
        "iniziato": data_da_sorgente(iniziato, FMT_DT_DB),
        "finito": data_da_sorgente(finito, FMT_DT_DB),
        "updated": updated_dt,
        "token_in": intero_o_zero(tin),
        "token_out": intero_o_zero(tout),
        "token_cache": intero_o_zero(tcache),
        "costo_cent": intero_o_zero(costo),
    }


def valori_riga(modulo, record, caricato_dt):
    """Tupla SQL per una riga. Tutti i testi passano da lit() (hex), mai interpolazione grezza."""
    dt_sql = modulo.data_sql
    return "(" + ",".join([
        modulo.lit(record["run_id"]),
        modulo.lit(record["agent_id"]),
        modulo.lit(record["agente"]),
        modulo.lit(record["ticket"]),
        modulo.lit(record["source"]),
        modulo.lit(record["reason"]),
        modulo.lit(record["parent_run"]),
        modulo.lit(record["ruolo"]),
        modulo.lit(record["stato"]),
        str(record["token_in"]),
        str(record["token_out"]),
        str(record["token_cache"]),
        str(record["costo_cent"]),
        dt_sql(record["iniziato"]) if record["iniziato"] else "NULL",
        dt_sql(record["finito"]) if record["finito"] else "NULL",
        dt_sql(caricato_dt),
    ]) + ")"


def sql_scrittura(modulo, lotto, caricato_dt):
    """INSERT ... ON DUPLICATE KEY UPDATE: stato, finito, token e costo possono cambiare."""
    valori = ",\n".join(valori_riga(modulo, r, caricato_dt) for r in lotto)
    return (
        "INSERT INTO pk_agenti.run_log (run_id, agent_id, agente, ticket, source, reason, "
        "parent_run, ruolo, stato, token_in, token_out, token_cache, costo_cent, "
        "iniziato_at, finito_at, caricato_at) VALUES\n"
        + valori
        + "\nON DUPLICATE KEY UPDATE stato=VALUES(stato), finito_at=VALUES(finito_at), "
        "token_in=VALUES(token_in), token_out=VALUES(token_out), "
        "token_cache=VALUES(token_cache), costo_cent=VALUES(costo_cent);"
    )


def parse_iso_utc(testo):
    dt = datetime.fromisoformat(testo)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def leggi_watermark(da_iso):
    """Ordine: --da esplicito, poi file watermark, poi 48 ore fa (prima esecuzione)."""
    if da_iso:
        return parse_iso_utc(da_iso)
    if os.path.isfile(WATERMARK_FILE):
        with open(WATERMARK_FILE, encoding="utf-8") as file_wm:
            return parse_iso_utc(file_wm.read().strip())
    return datetime.now(UTC) - FINESTRA_PRIMA_ESECUZIONE


def scrivi_watermark(dt_utc):
    """Scrittura atomica: il file cambia solo a scrittura MariaDB riuscita."""
    os.makedirs(os.path.dirname(WATERMARK_FILE), exist_ok=True)
    temporaneo = WATERMARK_FILE + ".tmp"
    with open(temporaneo, "w", encoding="utf-8") as file_wm:
        file_wm.write(dt_utc.isoformat() + "\n")
    os.replace(temporaneo, WATERMARK_FILE)


def esegui_caricamento(modulo, records, caricato_dt):
    """Scrive a lotti da DIMENSIONE_LOTTO. Un errore interrompe senza avanzare il watermark."""
    for inizio in range(0, len(records), DIMENSIONE_LOTTO):
        lotto = records[inizio:inizio + DIMENSIONE_LOTTO]
        modulo.esegui(sql_scrittura(modulo, lotto, caricato_dt), False)


def costruisci_parser():
    parser = argparse.ArgumentParser(description="Copia run Paperclip su pk_agenti.run_log")
    parser.add_argument("--da", metavar="ISO", help="forza il watermark di partenza (ISO 8601)")
    parser.add_argument("--prova", action="store_true", help="stampa l'SQL senza scrivere")
    return parser


def main(argv=None):
    args = costruisci_parser().parse_args(argv)
    try:
        partenza = leggi_watermark(args.da)
        righe = leggi_sorgente(partenza.isoformat())
        records = [record_da_riga(riga) for riga in righe]
        if not records:
            print(json.dumps({"ok": True, "caricati": 0, "watermark": partenza.isoformat()}))
            return 0
        nuovo_watermark = records[-1]["updated"]
        if args.prova:
            modulo = carica_modulo_pk()
            caricato_dt = datetime.now(UTC).replace(tzinfo=None)
            sql = sql_scrittura(modulo, records[:DIMENSIONE_LOTTO], caricato_dt)
            print(json.dumps({
                "ok": True, "prova": True, "previsti": len(records),
                "watermark_proposto": nuovo_watermark.isoformat(),
                "sql_primo_lotto": sql[:PROVA_MAX_CARATTERI],
            }, ensure_ascii=False))
            return 0
        modulo = carica_modulo_pk()
        caricato_dt = datetime.now(UTC).replace(tzinfo=None)
        esegui_caricamento(modulo, records, caricato_dt)
        scrivi_watermark(nuovo_watermark)
        print(json.dumps({
            "ok": True, "caricati": len(records), "watermark": nuovo_watermark.isoformat(),
        }))
        return 0
    except Exception as errore:  # top-level CLI: ogni errore diventa JSON con exit 2
        print(json.dumps({"ok": False, "errore": str(errore)[:400]}, ensure_ascii=False))
        return 2


if __name__ == "__main__":
    sys.exit(main())
