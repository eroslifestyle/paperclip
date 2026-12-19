#!/usr/bin/env python3
"""
Attese cliente nei ticket Paperclip (regola di Eros del 14/12/2026).

Passo 1: al terzo tentativo fallito su un ticket in attesa di un cliente
manda UN sollecito (commento all'agente assegnato) e registra il ticket
in stato.json.
Passo 2: se dopo 72 ore il cliente non risponde, cancella il ticket e lo
registra in 'cancellati'. Il dispatcher Telegram legge stato.json: questo
script non apre ticket nuovi.

Uso (PGPASSWORD arriva dal vault, non viene mai scritto nel file):
    secret run paperclip-db -- python3 -I attese-clienti.py --prova

--prova: stampa le azioni senza PATCH e senza scrivere lo stato.
"""

import argparse
import json
import os
import re
import subprocess
import sys
import urllib.request
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

def porta_pg_paperclip(default="54329"):
    """Porta reale del Postgres embedded di Paperclip: riga 4 di postmaster.pid (cambia se 54329 e' occupata dal tunnel ssh)."""
    try:
        with open(os.path.expanduser("~/.paperclip/instances/default/db/postmaster.pid"), encoding="utf-8") as f:
            p = int(f.read().splitlines()[3].strip())
        if 1024 <= p <= 65535:
            return str(p)
    except (OSError, ValueError, IndexError):
        pass
    return default


PSQL = "/opt/metasploit-framework/embedded/bin/psql"
DB_ARGS = [
    # KRE-25490: il Postgres embedded di Paperclip dal 18/12 04:33 ascolta su 54330;
    # 54329 e' occupato dal tunnel ssh verso pk-n8n (::1) e rifiuta 127.0.0.1.
    "-h", "127.0.0.1", "-p", porta_pg_paperclip(), "-U", "paperclip", "-d", "paperclip",
    "-tA", "-F", "\t", "-c",
]
AMBIENTE_SQL_PATH = "/usr/bin:/bin"
API_ISSUES_URL = "http://127.0.0.1:3100/api/issues/"
STATO_PATH = os.path.expanduser("~/.local/share/pk-attese-clienti/stato.json")
TIMEOUT_SQL_S = 60
TIMEOUT_API_S = 120
MAX_SOLLECITI_PER_ESECUZIONE = 10
RUN_DA_VALUTARE = 3
ORE_SCADENZA_SOLLECITO = 72
LUNGHEZZA_REGEX = 200
LUNGHEZZA_PRIMI = 80
LUNGHEZZA_CORPO_SQL = 400
STATI_CHIUSI = ("done", "cancelled")
CHIAVE_CONTEGGIO = {"rimuovi": "rimossi", "cancella": "cancellati", "attendi": "attesi"}

# Un primo commento di run che dice "nulla di nuovo" equivale a un run fallito.
RE_ATTESA_INVARIATA = re.compile(
    r"^\W*(\*\*)?(nessuna (azione|novit|modific|nuova)|nessun (cambi|aggiorn|nuovo|intervento)"
    r"|niente di nuovo|stato invariato|invariato|nulla da fare|no(thing)? (new|action|change)"
    r"|no-op|resta (in|`)|il ticket resta|ticket resta|confermo (lo stato|che)"
    r"|già (gestit|registrat|chius))",
    re.IGNORECASE,
)
RE_PRIMI_80 = re.compile(r"nessuna azione|KRE-\d+ resta", re.IGNORECASE)
RE_RISPOSTA_CLIENTE = re.compile(r"dal (?:cliente|team) .* da Telegram", re.IGNORECASE)  # 17/12: Giorgio e Uarda ora «team» (in NIPEC/PHD Giorgio e' anche il cliente)

TESTO_SOLLECITO = (
    "[attese-clienti] Terzo tentativo senza progressi su questo ticket "
    "(regola di Eros del 14/12/2026).\n"
    "- Se il ticket aspetta un cliente: mandagli ORA un solo messaggio di sollecito "
    "nel suo canale abituale (con notifica-fondatore.py --risposta-chat), poi lascia il ticket `in_progress` con il monitor `external_service` (nextCheckAt entro 24 h) e il commento "
    "`ATTESA CLIENTE: <chi> · <cosa> · sollecitato il <data>`. Mai `blocked` senza ticket bloccante: viene rifiutato.\n"
    "- Se dopo 3 giorni il cliente non risponde, il ticket viene cancellato in automatico. "
    "Se risponde dopo, si apre un ticket nuovo.\n"
    "- Se il ticket NON aspetta un cliente: chiudilo `done` se è finito, "
    "oppure passalo a Boss con `BLOCCO:` e il motivo."
)
TESTO_CANCELLAZIONE = (
    "[attese-clienti] Cancellato in automatico: nessuna risposta del cliente in 3 giorni "
    "dal sollecito (regola di Eros del 14/12/2026). Se il cliente risponde, "
    "il dispatcher apre un ticket nuovo."
)

# Ultimi 3 run per ticket (finiti negli ultimi 2 giorni) con il primo commento di ciascuno.
SQL_RUN_RECENTI = r"""
WITH cand AS (
  SELECT id, identifier, title, assignee_agent_id
  FROM issues
  WHERE status IN ('in_progress', 'in_review', 'blocked') AND assignee_agent_id IS NOT NULL
),
ult AS (
  SELECT c.id AS issue_id, c.identifier, c.title, c.assignee_agent_id AS agent_id,
         r.id AS run_id, r.status AS run_status,
         row_number() OVER (PARTITION BY c.id ORDER BY r.started_at DESC) AS rn
  FROM cand c
  JOIN heartbeat_runs r ON r.issue_id = c.id AND r.agent_id = c.assignee_agent_id
                     AND coalesce(r.error, '') NOT LIKE '%cache_control.ttl%'  -- 14/12: errore del router, non un tentativo dell'agente
  WHERE r.status IN ('succeeded', 'failed')
    AND r.finished_at > now() - interval '2 days'
)
SELECT u.issue_id, u.identifier, regexp_replace(u.title, '[\t\r\n]+', ' ', 'g'), u.agent_id,
       u.run_status, (fc.run_id IS NOT NULL)::text, COALESCE(fc.body, '')
FROM ult u
LEFT JOIN LATERAL (
  SELECT ic.created_by_run_id AS run_id,
         left(regexp_replace(ic.body, '\s+', ' ', 'g'), __LUNGHEZZA__) AS body
  FROM issue_comments ic
  WHERE ic.created_by_run_id = u.run_id AND ic.deleted_at IS NULL
  ORDER BY ic.created_at
  LIMIT 1
) fc ON true
WHERE u.rn <= 3
ORDER BY u.issue_id, u.rn
"""

# Stato dei ticket in solleciti, con i commenti utente (la risposta del cliente).
SQL_STATO_TICKET = r"""
SELECT i.id, i.status,
       regexp_replace(i.title, '[\t\r\n]+', ' ', 'g'),
       COALESCE(extract(epoch FROM ic.created_at)::text, ''),
       regexp_replace(COALESCE(ic.body, ''), '\s+', ' ', 'g'),
       COALESCE(ic.author_type, '')
FROM issues i
LEFT JOIN issue_comments ic
       ON ic.issue_id = i.id AND ic.author_type IN ('user', 'agent') AND ic.deleted_at IS NULL
WHERE i.id IN (__IDS__)
"""


@dataclass(frozen=True)
class Esecuzione:
    """Modalità di esecuzione (prova o reale) e istante di riferimento in UTC."""

    prova: bool
    adesso: datetime


def sql(query: str) -> list[list[str]]:
    """Esegue una query psql e restituisce le righe divise per tab."""
    risultato = subprocess.run(
        [PSQL, *DB_ARGS, query],
        capture_output=True,
        text=True,
        timeout=TIMEOUT_SQL_S,
        env={"PGPASSWORD": os.environ.get("PGPASSWORD", ""), "PATH": AMBIENTE_SQL_PATH},
        check=False,
    )
    if risultato.returncode != 0:
        raise RuntimeError(f"psql fallito: {risultato.stderr.strip()}")
    return [riga.split("\t") for riga in risultato.stdout.split("\n") if riga]


def patch_issue(issue_id: str, corpo: dict) -> None:
    """Invia una PATCH all'API Paperclip (solo loopback)."""
    richiesta = urllib.request.Request(
        API_ISSUES_URL + str(uuid.UUID(issue_id)),
        data=json.dumps(corpo).encode("utf-8"),
        method="PATCH",
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(richiesta, timeout=TIMEOUT_API_S) as risposta:
        risposta.read()


def carica_stato() -> dict:
    """Legge stato.json; se non esiste restituisce uno stato vuoto."""
    if not os.path.exists(STATO_PATH):
        return {"solleciti": {}, "cancellati": {}}
    with open(STATO_PATH, encoding="utf-8") as file_stato:
        dati = json.load(file_stato)
    dati.setdefault("solleciti", {})
    dati.setdefault("cancellati", {})
    return dati


def salva_stato(stato: dict) -> None:
    """Scrive stato.json in modo atomico (file .tmp + os.replace)."""
    os.makedirs(os.path.dirname(STATO_PATH), exist_ok=True)
    tmp = STATO_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as file_tmp:
        json.dump(stato, file_tmp, ensure_ascii=False, indent=2)
        file_tmp.flush()
        os.fsync(file_tmp.fileno())
    os.replace(tmp, STATO_PATH)


def run_fallito(stato_run: str, presente: bool, corpo: str) -> bool:
    """Un run è fallito se è 'failed', non ha commenti o il primo commento è un «nulla di nuovo»."""
    if stato_run == "failed" or not presente:
        return True
    testo = " ".join(corpo.split())
    return bool(
        RE_ATTESA_INVARIATA.search(testo[:LUNGHEZZA_REGEX])
        or RE_PRIMI_80.search(testo[:LUNGHEZZA_PRIMI])
    )


def e_terzo_fallito(run: list[tuple[str, bool, str]]) -> bool:
    """Vero solo se ci sono esattamente 3 run e sono tutti falliti."""
    return len(run) == RUN_DA_VALUTARE and all(run_fallito(*esito) for esito in run)


def leggi_run_per_ticket() -> dict[str, dict]:
    """Raggruppa per ticket gli ultimi run valutabili, ordinati dal più recente."""
    ticket: dict[str, dict] = {}
    query = SQL_RUN_RECENTI.replace("__LUNGHEZZA__", str(LUNGHEZZA_CORPO_SQL))
    for issue_id, identifier, title, agent_id, stato_run, presente, corpo in sql(query):
        if not identifier:  # chat permanenti (es. «Chat with Boss») senza KRE-N: mai sollecitate (PATCH 422)
            continue
        voce = ticket.setdefault(
            issue_id,
            {"identifier": identifier, "title": title, "agent_id": agent_id, "run": []},
        )
        voce["run"].append((stato_run, presente == "true", corpo))
    return ticket


def applica_sollecito(stato: dict, issue_id: str, ticket: dict, ex: Esecuzione) -> str:
    """Manda il sollecito e registra il ticket in 'solleciti'."""
    if ex.prova:
        return "SOLLECITEREI"
    patch_issue(issue_id, {"comment": TESTO_SOLLECITO})
    stato["solleciti"][issue_id] = {
        "identifier": ticket["identifier"],
        "agent_id": ticket["agent_id"],
        "sollecito_at": ex.adesso.isoformat(timespec="seconds"),
    }
    salva_stato(stato)
    return "SOLLECITATO"


def passo_solleciti(stato: dict, ex: Esecuzione) -> tuple[int, int]:
    """Passo 1: sollecita i ticket al terzo tentativo fallito. Restituisce (sollecitati, errori)."""
    sollecitati = 0
    errori = 0
    for issue_id, ticket in leggi_run_per_ticket().items():
        if sollecitati >= MAX_SOLLECITI_PER_ESECUZIONE:
            break
        if issue_id in stato["solleciti"] or ticket["identifier"] in stato["cancellati"]:
            continue
        if not e_terzo_fallito(ticket["run"]):
            continue
        try:
            esito = applica_sollecito(stato, issue_id, ticket, ex)
        except Exception as err:  # un ticket in errore non ferma gli altri
            errori += 1
            print(f"[ERRORE] {ticket['identifier']}: {err}", file=sys.stderr)
            continue
        sollecitati += 1
        print(f"[{esito}] {ticket['identifier']} · {ticket['title']}")
    return sollecitati, errori


def carica_stato_ticket(issue_ids: list[str]) -> dict[str, dict]:
    """Legge status, titolo e istanti delle risposte del cliente per i ticket in solleciti."""
    if not issue_ids:
        return {}
    ids_sql = ", ".join(f"'{uuid.UUID(issue_id)}'" for issue_id in issue_ids)
    dettagli: dict[str, dict] = {}
    query = SQL_STATO_TICKET.replace("__IDS__", ids_sql)
    for issue_id, status, title, epoch, corpo, autore in sql(query):
        dettaglio = dettagli.setdefault(
            issue_id, {"status": status, "title": title, "risposte": [], "attese": []}
        )
        if epoch and autore == "user" and RE_RISPOSTA_CLIENTE.search(corpo):
            dettaglio["risposte"].append(float(epoch))
        if epoch and autore == "agent" and "ATTESA CLIENTE" in corpo:
            dettaglio["attese"].append(float(epoch))
    return dettagli


def decidi_scadenza(dettaglio: dict | None, sollecito_dt: datetime, adesso: datetime) -> str:
    """Decide se rimuovere la voce, cancellare il ticket o attendere."""
    if dettaglio is None or dettaglio["status"] in STATI_CHIUSI:
        return "rimuovi"
    if any(ts > sollecito_dt.timestamp() for ts in dettaglio["risposte"]):
        return "rimuovi"
    if adesso - sollecito_dt < timedelta(hours=ORE_SCADENZA_SOLLECITO):
        return "attendi"
    # 17/12: si cancella solo un'attesa cliente dichiarata: ticket in_progress (monitor external_service) o blocked + «ATTESA CLIENTE» dopo il sollecito.
    # Altrimenti (ticket che non aspettava un cliente, es. un ticket-contenitore) si toglie solo la voce.
    dichiarata = any(ts > sollecito_dt.timestamp() for ts in dettaglio["attese"])
    return "cancella" if dettaglio["status"] in ("blocked", "in_progress") and dichiarata else "rimuovi"


def _rimuovi_voce(stato: dict, issue_id: str, voce: dict, ex: Esecuzione) -> None:
    """Toglie la voce da 'solleciti' senza cancellare nulla."""
    if ex.prova:
        print(f"[RIMUOVEREI] {voce['identifier']}")
        return
    del stato["solleciti"][issue_id]
    salva_stato(stato)
    print(f"[RIMOSSO] {voce['identifier']}")


def _cancella_ticket(
    stato: dict, issue_id: str, voce: dict, dettaglio: dict, ex: Esecuzione
) -> None:
    """Cancella il ticket dopo 72 ore senza risposta e lo registra in 'cancellati'."""
    if ex.prova:
        print(f"[CANCELLEREI] {voce['identifier']} · {dettaglio['title']}")
        return
    patch_issue(issue_id, {"status": "cancelled", "comment": TESTO_CANCELLAZIONE})
    stato["cancellati"][voce["identifier"]] = {
        "issue_id": issue_id,
        "title": dettaglio["title"],
        "agent_id": voce["agent_id"],
        "cancellato_at": ex.adesso.isoformat(timespec="seconds"),
    }
    del stato["solleciti"][issue_id]
    salva_stato(stato)
    print(f"[CANCELLATO] {voce['identifier']} · {dettaglio['title']}")


def _gestisci_voce(
    stato: dict, issue_id: str, voce: dict, dettaglio: dict | None, ex: Esecuzione
) -> str:
    """Applica la decisione di scadenza a una voce di 'solleciti'."""
    sollecito_dt = datetime.fromisoformat(voce["sollecito_at"])
    azione = decidi_scadenza(dettaglio, sollecito_dt, ex.adesso)
    if azione == "cancella":
        _cancella_ticket(stato, issue_id, voce, dettaglio, ex)
    elif azione == "rimuovi":
        _rimuovi_voce(stato, issue_id, voce, ex)
    else:
        print(f"[ATTESA] {voce['identifier']} · sollecito del {voce['sollecito_at']}")
    return azione


def passo_scadenze(stato: dict, ex: Esecuzione) -> dict[str, int]:
    """Passo 2: applica le scadenze alle voci di 'solleciti'. Restituisce i conteggi."""
    conteggi = {"rimossi": 0, "cancellati": 0, "attesi": 0, "errori": 0}
    dettagli = carica_stato_ticket(list(stato["solleciti"]))
    for issue_id, voce in list(stato["solleciti"].items()):
        try:
            azione = _gestisci_voce(stato, issue_id, voce, dettagli.get(issue_id), ex)
        except Exception as err:  # un ticket in errore non ferma gli altri
            conteggi["errori"] += 1
            print(f"[ERRORE] {voce['identifier']}: {err}", file=sys.stderr)
            continue
        conteggi[CHIAVE_CONTEGGIO[azione]] += 1
    return conteggi


def main(argv: list[str] | None = None) -> int:
    """Punto di ingresso CLI: esegue passo 1 e passo 2 e stampa il riepilogo."""
    parser = argparse.ArgumentParser(description="Gestione attese cliente nei ticket Paperclip.")
    parser.add_argument("--prova", action="store_true", help="stampa le azioni senza PATCH e senza scrivere lo stato")
    args = parser.parse_args(argv)
    if not os.environ.get("PGPASSWORD"):
        print("PGPASSWORD assente: lancia con `secret run paperclip-db -- python3 -I ...`", file=sys.stderr)
        return 2
    ex = Esecuzione(prova=args.prova, adesso=datetime.now(timezone.utc))
    try:
        stato = carica_stato()
        sollecitati, errori_solleciti = passo_solleciti(stato, ex)
        conteggi = passo_scadenze(stato, ex)
    except (RuntimeError, OSError, subprocess.SubprocessError, ValueError) as err:
        print(f"ERRORE: {err}", file=sys.stderr)
        return 1
    modo = " (prova)" if ex.prova else ""
    print(
        f"Riepilogo{modo}: solleciti={sollecitati} cancellati={conteggi['cancellati']} "
        f"rimossi={conteggi['rimossi']} attesi={conteggi['attesi']} "
        f"errori={errori_solleciti + conteggi['errori']}"
    )
    return 1 if errori_solleciti or conteggi["errori"] else 0


if __name__ == "__main__":
    sys.exit(main())
