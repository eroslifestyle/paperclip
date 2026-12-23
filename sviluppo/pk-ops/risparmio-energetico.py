#!/usr/bin/env python3
"""Risparmio energetico di Paperclip legato al limite settimanale Anthropic.

Ogni 5 minuti legge l'uso del limite settimanale. Oltre la soglia mette in
pausa gli agenti claude_local non vitali e avvisa Eros su Telegram. Al reset
del limite riprende da solo gli agenti che aveva fermato.

Uso:
  python3 -I risparmio-energetico.py --prova   # simula, nessuna azione
  python3 -I risparmio-energetico.py --stato   # stampa stato e percentuale
  python3 -I risparmio-energetico.py           # giro reale (cron/systemd)
"""
import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

# Soglia di percentuale del limite settimanale che attiva il risparmio.
SOGLIA_PERCENT = 90.0
CREDENTIALS_PATH = "/home/mrxxx/.paperclip/claude-agenti-config/.credentials.json"  # KRE-25527: la flotta usa erosdegrande, non piu' l'account personale del PC
USAGE_URL = "https://api.anthropic.com/api/oauth/usage"
USAGE_TIMEOUT_S = 20
USAGE_BETA = "oauth-2025-04-20"
USAGE_USER_AGENT = "claude-code/2.1"

PAPERCLIP_API = "http://127.0.0.1:3100"
PAPERCLIP_TIMEOUT_S = 60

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


PSQL_BIN = "/opt/metasploit-framework/embedded/bin/psql"
DB_HOST = "127.0.0.1"
DB_PORT = os.environ.get("PGPORT") or porta_pg_paperclip()  # KRE-25492: porta letta da postmaster.pid
DB_USER = "paperclip"
DB_NAME = "paperclip"
DB_TIMEOUT_S = 60
SQL_CANDIDATI = (
    "select id,name,status from agents "
    "where adapter_type='claude_local' and status not in ('terminated','paused')"
)
SQL_TUTTI_AGENTI = "select id,name,status from agents"
# Stati "fermi" da riprendere al risveglio (Eros 23/12: chi va in pausa durante il risparmio riparte al reset, da chiunque sia stato fermato).
STATI_FERMI = ("paused", "pausing")
VERIFICA_RITARDO_MINUTI = 20  # risveglio atteso entro 20 min dal reset: oltre = guasto, la verifica lo forza
TIMER_RISPARMIO = "pk-risparmio-energetico.timer"
SQL_URGENTI = (
    "select distinct assignee_agent_id from issues "
    "where priority='critical' and status in ('todo','in_progress') "
    "and assignee_agent_id is not null"
)
# Chiude i run legacy cancellati senza processo: senza questa conferma l'agente
# resta 'paused' anche dopo un resume 200 (pendingReason legacy_stop_unproven).
SQL_CONFERMA_STOP = (
    """update heartbeat_runs set result_json = jsonb_set(coalesce(result_json,'{}'::jsonb), '{executionCancellation}', coalesce(result_json->'executionCancellation','{}'::jsonb) || '{"state":"acknowledged","pkNota":"risparmio-energetico: run legacy cancellato e chiuso, senza processo"}'::jsonb) where agent_id in (__AGENTI__) and status='cancelled' and runtime_mode='legacy' and process_pid is null and process_group_id is null and finished_at is not null and coalesce(result_json->'executionCancellation'->>'state','') <> 'acknowledged' returning id"""
)
UUID_RE = re.compile(r"[0-9a-f-]{36}")

TELEGRAM_CONFIG_PATH = (
    "/mnt/nvme2/projects/Progetti/PragmaKreative/marketing/libreria/"
    "strumenti/telegram-topic-agenzia.json"
)
NOTIFICA_SCRIPT = (
    "/mnt/nvme2/projects/Progetti/PragmaKreative/marketing/libreria/"
    "strumenti/notifica-fondatore.py"
)
SECRET_BIN = "/home/mrxxx/.local/bin/secret"
SECRET_NAMESPACE_TELEGRAM = "telegram-dispatcher"
HOME_DIR = "/home/mrxxx"
TELEGRAM_CHAT_ID = "-1004324164275"
TELEGRAM_THREAD_ID = "8564"
TELEGRAM_TIMEOUT_S = 120
TICKET_ID = "KRE-23720"
NOMI_AGENTI_VITALI = ("Boss", "Gina", "Segreteria", "SegreteriaExec")  # Gina = segretaria personale di Eros (Eros 14/12)
FUSO_ITALIA = "Europe/Rome"

STATO_DIR = os.path.expanduser("~/.local/share/pk-risparmio-energetico")
STATO_PATH = os.path.join(STATO_DIR, "stato.json")
EVENTI_PATH = os.path.join(STATO_DIR, "eventi.jsonl")

STATO_STATUS_PAUSED = "paused"
STATO_STATUS_IDLE = "idle"
# Dopo l'uscita un agente può restare 'paused' per qualche minuto: si ritenta dopo questo tempo.
CODA_VERIFICA_MINUTI = 10


def leggi_token() -> str:
    """Restituisce il token OAuth senza mai stamparlo."""
    with open(CREDENTIALS_PATH, encoding="utf-8") as file_credenziali:
        credenziali = json.load(file_credenziali)
    token = credenziali["claudeAiOauth"]["accessToken"]
    if not token:
        raise RuntimeError("token OAuth vuoto nel file credenziali")
    return token


def estrai_limite(dati: dict) -> tuple[float, datetime]:
    """Ricava percentuale e reset del limite settimanale dalla risposta."""
    for voce in dati.get("limits") or []:
        if voce.get("kind") == "weekly_all":
            percento = float(voce["percent_precise"])
            return percento, datetime.fromisoformat(voce["resets_at"])
    seven_day = dati.get("seven_day") or {}
    if "utilization" in seven_day and "resets_at" in seven_day:
        percento = float(seven_day["utilization"])
        return percento, datetime.fromisoformat(seven_day["resets_at"])
    raise ValueError("limite settimanale non trovato nella risposta")


def leggi_limite() -> tuple[float, datetime]:
    """Interroga l'endpoint di uso Anthropic; non logga mai il token."""
    richiesta = urllib.request.Request(
        USAGE_URL,
        headers={
            "Authorization": f"Bearer {leggi_token()}",
            "anthropic-beta": USAGE_BETA,
            "User-Agent": USAGE_USER_AGENT,
        },
    )
    with urllib.request.urlopen(richiesta, timeout=USAGE_TIMEOUT_S) as risposta:
        dati = json.load(risposta)
    return estrai_limite(dati)


def esegui_sql(sql: str) -> list[list[str]]:
    """Esegue una query su Paperclip via psql; la password arriva da PGPASSWORD."""
    password = os.environ.get("PGPASSWORD")
    if not password:
        raise RuntimeError(
            "PGPASSWORD mancante: lancia lo script con "
            "`secret run paperclip-db -- ...`"
        )
    ambiente = {**os.environ, "PGPASSWORD": password}
    comando = [
        PSQL_BIN, "-h", DB_HOST, "-p", DB_PORT, "-U", DB_USER,
        "-d", DB_NAME, "-At", "-F", "|", "-c", sql,
    ]
    risultato = subprocess.run(
        comando, capture_output=True, text=True,
        timeout=DB_TIMEOUT_S, env=ambiente, check=False,
    )
    if risultato.returncode != 0:
        raise RuntimeError(f"psql fallito: {risultato.stderr.strip()}")
    return [riga.split("|") for riga in risultato.stdout.splitlines() if riga]


def carica_agenti() -> dict[str, dict[str, str]]:
    """Mappa id agente -> nome e stato, per tutti gli agenti."""
    return {
        riga[0]: {"name": riga[1], "status": riga[2]}
        for riga in esegui_sql(SQL_TUTTI_AGENTI)
        if len(riga) >= 3
    }


def carica_candidati() -> list[str]:
    """Agenti claude_local attivi (non in pausa, non terminati)."""
    return [riga[0] for riga in esegui_sql(SQL_CANDIDATI) if riga]


def carica_urgenti() -> set[str]:
    """Agenti con almeno un ticket critico aperto."""
    return {riga[0] for riga in esegui_sql(SQL_URGENTI) if riga}


def carica_agenti_telegram() -> set[str]:
    """Id delle segretarie dei clienti dal file di configurazione Telegram."""
    with open(TELEGRAM_CONFIG_PATH, encoding="utf-8") as file_config:
        config = json.load(file_config)
    gruppi = config.get("gruppi_clienti") or {}
    valori = gruppi.values() if isinstance(gruppi, dict) else gruppi
    return {
        str(gruppo["agente_ascolto_id"])
        for gruppo in valori
        if isinstance(gruppo, dict) and gruppo.get("agente_ascolto_id")
    }


def calcola_vitali(agenti: dict, urgenti: set[str]) -> set[str]:
    """Agenti che non vanno mai messi in pausa."""
    boss = {
        id_agente for id_agente, dati in agenti.items()
        if dati["name"] in NOMI_AGENTI_VITALI
    }
    return boss | carica_agenti_telegram() | urgenti


def stato_vuoto() -> dict:
    """Stato di Paperclip quando il risparmio non è attivo."""
    return {
        "attivo": False,
        "entrato_at": None,
        "resets_at": None,
        "percento_ingresso": None,
        "in_pausa_da_noi": [],
        "ripresi_per_urgenza": [],
        "da_verificare": [],
        "uscito_at": None,
        "gia_in_pausa": [],
    }


def carica_stato() -> dict:
    """Legge lo stato salvato; se manca parte da quello vuoto."""
    if not os.path.exists(STATO_PATH):
        return stato_vuoto()
    with open(STATO_PATH, encoding="utf-8") as file_stato:
        return {**stato_vuoto(), **json.load(file_stato)}


def salva_stato(stato: dict) -> None:
    """Scrittura atomica: file temporaneo poi os.replace."""
    os.makedirs(STATO_DIR, exist_ok=True)
    descrittore, percorso_tmp = tempfile.mkstemp(
        dir=STATO_DIR, prefix=".stato-", suffix=".tmp"
    )
    with os.fdopen(descrittore, "w", encoding="utf-8") as file_tmp:
        json.dump(stato, file_tmp, ensure_ascii=False, indent=2)
    os.replace(percorso_tmp, STATO_PATH)


def registra_evento(azione: str, dettagli: dict) -> None:
    """Aggiunge una riga JSON al log degli eventi."""
    os.makedirs(STATO_DIR, exist_ok=True)
    riga = {
        "ts": datetime.now(timezone.utc).isoformat(),
        "azione": azione,
        "dettagli": dettagli,
    }
    with open(EVENTI_PATH, "a", encoding="utf-8") as file_eventi:
        file_eventi.write(json.dumps(riga, ensure_ascii=False) + "\n")


def chiama_api(id_agente: str, verbo: str) -> bool:
    """POST /api/agents/<id>/<verbo>; True se la risposta è 2xx."""
    url = (
        f"{PAPERCLIP_API}/api/agents/"
        f"{urllib.parse.quote(id_agente, safe='')}/{verbo}"
    )
    richiesta = urllib.request.Request(
        url, data=b"{}", method="POST",
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(richiesta, timeout=PAPERCLIP_TIMEOUT_S) as risposta:
            return 200 <= risposta.status < 300
    except (urllib.error.URLError, OSError) as errore:
        print(f"API {verbo} {id_agente} fallita: {errore}", file=sys.stderr)
        return False


def conferma_stop_vecchi(id_agenti: list[str], prova: bool) -> int:
    """Chiude i vecchi run legacy degli agenti, così il resume si completa."""
    validi = [id_agente for id_agente in id_agenti if UUID_RE.fullmatch(id_agente)]
    if len(validi) != len(id_agenti):
        print(f"id scartati (non UUID): {len(id_agenti) - len(validi)}", file=sys.stderr)
    if not validi:
        return 0
    if prova:
        print(f"[PROVA] conferma_stop su {len(validi)} agenti")
        return 0
    lista = ", ".join(f"'{id_agente}'" for id_agente in validi)
    righe = esegui_sql(SQL_CONFERMA_STOP.replace("__AGENTI__", lista))
    registra_evento("conferma_stop", {"agenti": validi, "run": len(righe)})
    return len(righe)


def agisci_su_agente(id_agente: str, verbo: str, prova: bool) -> bool:
    """Esegue pause/resume su un agente; in prova stampa soltanto."""
    if prova:
        print(f"[PROVA] {verbo} {id_agente}")
        return True
    riuscito = chiama_api(id_agente, verbo)
    registra_evento(verbo, {"id": id_agente, "ok": riuscito})
    return riuscito


def agisci_su_lista(ids: list[str], verbo: str, prova: bool) -> tuple[list[str], int]:
    """Applica il verbo a ogni id; restituisce riusciti e numero di errori."""
    riusciti = [id_agente for id_agente in ids if agisci_su_agente(id_agente, verbo, prova)]
    falliti = [id_agente for id_agente in ids if id_agente not in riusciti]
    if verbo == "pause" and falliti and not prova:  # timeout API ma pausa avvenuta: va comunque ripresa al reset
        stati = carica_agenti()
        riusciti += [i for i in falliti if stati.get(i, {}).get("status") == STATO_STATUS_PAUSED]
    return riusciti, len(ids) - len(riusciti)


def testo_entrata(percento: float, numero: int, resets_at: datetime) -> str:
    """Messaggio Telegram di ingresso nel risparmio energetico."""
    data_reset = resets_at.astimezone(ZoneInfo(FUSO_ITALIA)).strftime("%d/%m %H:%M")
    return "\n".join([
        "[Organizzazione · Allarme limite Anthropic]",
        "",
        f"🔴 Limite settimanale Anthropic al {percento:.0f}%: Paperclip in "
        f"risparmio energetico. {numero} agenti in pausa, attivi solo Boss, "
        "segretarie dei clienti e ticket urgenti. Riparte da solo al reset "
        f"del {data_reset}. {TICKET_ID}",
        "",
        "Serve da te: niente",
    ])


def testo_uscita(percento: float, numero: int) -> str:
    """Messaggio Telegram di uscita dal risparmio energetico."""
    return "\n".join([
        "[Organizzazione · Limite Anthropic azzerato]",
        "",
        f"🟢 Limite settimanale azzerato ({percento:.0f}%): Paperclip esce dal "
        f"risparmio energetico, {numero} agenti ripartiti. {TICKET_ID}",
        "",
        "Serve da te: niente",
    ])


def avvisa(testo: str, prova: bool) -> bool:
    """Invia il messaggio Telegram tramite notifica-fondatore; True se ok."""
    if prova:
        print("[PROVA] testo Telegram:")
        print(testo)
        return True
    comando = [
        SECRET_BIN, "run", SECRET_NAMESPACE_TELEGRAM, "--",
        "env",
        f"TELEGRAM_CHAT_ID={TELEGRAM_CHAT_ID}",
        f"TELEGRAM_THREAD_ID={TELEGRAM_THREAD_ID}",
        "PK_RIEPILOGO_MATTINO_OFF=1",
        "python3", "-I", NOTIFICA_SCRIPT,
        "--ticket", TICKET_ID,
        "--priorita", "urgente",
        "--menziona", "Eros",
        "--testo", testo,
        "--testo-semplice",
    ]
    try:
        risultato = subprocess.run(
            comando, env={**os.environ, "HOME": HOME_DIR},
            capture_output=True, text=True,
            timeout=TELEGRAM_TIMEOUT_S, check=False,
        )
    except subprocess.TimeoutExpired:
        print("Telegram: timeout", file=sys.stderr)
        return False
    if risultato.returncode != 0:
        print(
            f"Telegram rc={risultato.returncode}\n"
            f"{risultato.stdout}{risultato.stderr}",
            file=sys.stderr,
        )
        return False
    return True


def concludi(
    stato: dict, testo: str | None, errori: int, prova: bool
) -> int:
    """Salva lo stato (se reale), poi invia l'eventuale avviso Telegram."""
    if prova:
        print(f"[PROVA] stato che verrebbe salvato: {json.dumps(stato, ensure_ascii=False)}")
    else:
        salva_stato(stato)
    if testo is None:
        return 1 if errori else 0
    inviato = avvisa(testo, prova)
    return 0 if inviato and errori == 0 else 1


def entra(
    percento: float, resets_at: datetime, candidati: list[str],
    vitali: set[str], prova: bool, agenti: dict | None = None,
) -> int:
    """Mette in pausa i candidati non vitali e attiva lo stato.

    Salva chi era GIA' fermo prima: solo quelli restano fermi al risveglio."""
    da_pausare = [id_agente for id_agente in candidati if id_agente not in vitali]
    messi_in_pausa, errori = agisci_su_lista(da_pausare, "pause", prova)
    nuovo = {
        "attivo": True,
        "entrato_at": datetime.now(timezone.utc).isoformat(),
        "resets_at": resets_at.isoformat(),
        "percento_ingresso": percento,
        "in_pausa_da_noi": messi_in_pausa,
        "ripresi_per_urgenza": [],
        "gia_in_pausa": sorted(
            id_agente for id_agente, dati in (agenti or {}).items()
            if dati.get("status") in STATI_FERMI
        ),
    }
    testo = testo_entrata(percento, len(messi_in_pausa), resets_at)
    return concludi(nuovo, testo, errori, prova)


def limite_azzerato(
    stato: dict, percento: float, resets_at: datetime, ora: datetime
) -> bool:
    """Vero se il reset è passato, oppure il limite è sceso con reset nuovo."""
    salvato = stato.get("resets_at")
    if salvato and ora >= datetime.fromisoformat(salvato):
        return True
    return percento < SOGLIA_PERCENT and resets_at.isoformat() != salvato


def esci(
    percento: float, stato: dict, agenti: dict, prova: bool
) -> int:
    """Riprende gli agenti messi in pausa da noi e chiude il risparmio."""
    da_riprendere = da_riprendere_al_risveglio(stato, agenti)
    conferma_stop_vecchi(da_riprendere, prova)
    ripresi, errori = agisci_su_lista(da_riprendere, "resume", prova)
    falliti = [id_agente for id_agente in da_riprendere if id_agente not in ripresi]
    if falliti:
        nuovo = {**stato_vuoto(), **stato, "in_pausa_da_noi": falliti,
                 "ripresi_per_urgenza": []}
        return concludi(nuovo, None, errori, prova)
    nuovo = {
        **stato_vuoto(),
        "da_verificare": ripresi,
        "uscito_at": datetime.now(timezone.utc).isoformat(),
    }
    return concludi(nuovo, testo_uscita(percento, len(ripresi)), errori, prova)


def da_riprendere_al_risveglio(stato: dict, agenti: dict) -> list[str]:
    """Tutti i fermi (paused/pausing), tranne chi era gia' fermo prima del risparmio."""
    gia = set(stato.get("gia_in_pausa") or [])
    nostri = set(stato.get("in_pausa_da_noi") or [])
    return sorted(
        id_agente for id_agente, dati in agenti.items()
        if dati.get("status") in STATI_FERMI
        and (id_agente in nostri or id_agente not in gia)
    )


def controlla_coda(stato: dict, agenti: dict, prova: bool) -> int:
    """Dopo l'uscita ritenta il resume di chi resta 'paused' oltre la soglia."""
    da_verificare = stato.get("da_verificare") or []
    if not da_verificare:
        return 0
    ancora_paused = [
        id_agente for id_agente in da_verificare
        if agenti.get(id_agente, {}).get("status") in STATI_FERMI
    ]
    if not ancora_paused:
        if prova:
            print("[PROVA] coda di verifica svuotata")
        else:
            salva_stato({**stato, "da_verificare": [], "uscito_at": None})
        return 0
    uscito_at = datetime.fromisoformat(stato["uscito_at"]) if stato.get("uscito_at") else None
    attesa = timedelta(minutes=CODA_VERIFICA_MINUTI)
    if uscito_at is None or datetime.now(timezone.utc) - uscito_at < attesa:
        return 0
    conferma_stop_vecchi(ancora_paused, prova)
    _, errori = agisci_su_lista(ancora_paused, "resume", prova)
    if prova:
        print("[PROVA] coda: ritento resume su", len(ancora_paused), "agenti")
        return 0
    registra_evento("coda_verifica", {"agenti": ancora_paused, "errori": errori})
    salva_stato({**stato, "uscito_at": datetime.now(timezone.utc).isoformat()})
    return 1 if errori else 0


def mantieni(
    stato: dict, candidati: list[str], vitali: set[str],
    urgenti: set[str], agenti: dict, prova: bool,
) -> int:
    """Gestisce il risparmio attivo: urgenze, rientri e nuovi agenti."""
    in_pausa = list(stato["in_pausa_da_noi"])
    ripresi = list(stato["ripresi_per_urgenza"])
    errori = 0

    da_riprendere = [
        id_agente for id_agente in in_pausa
        if id_agente in urgenti
        and agenti.get(id_agente, {}).get("status") == STATO_STATUS_PAUSED
    ]
    conferma_stop_vecchi(da_riprendere, prova)
    riusciti, nuovi_errori = agisci_su_lista(da_riprendere, "resume", prova)
    errori += nuovi_errori
    in_pausa = [id_agente for id_agente in in_pausa if id_agente not in riusciti]
    ripresi += riusciti

    da_rimettere = [
        id_agente for id_agente in ripresi
        if id_agente not in urgenti
        and agenti.get(id_agente, {}).get("status") == STATO_STATUS_IDLE
    ]
    riusciti, nuovi_errori = agisci_su_lista(da_rimettere, "pause", prova)
    errori += nuovi_errori
    ripresi = [id_agente for id_agente in ripresi if id_agente not in riusciti]
    in_pausa += riusciti

    nuovi = [
        id_agente for id_agente in candidati
        if id_agente not in vitali
        and id_agente not in in_pausa
        and id_agente not in ripresi
    ]
    riusciti, nuovi_errori = agisci_su_lista(nuovi, "pause", prova)
    errori += nuovi_errori
    in_pausa += riusciti

    nuovo = {**stato, "in_pausa_da_noi": in_pausa, "ripresi_per_urgenza": ripresi}
    return concludi(nuovo, None, errori, prova)


def esegui_giro(prova: bool) -> int:
    """Un giro completo: legge il limite, decide e agisce."""
    percento, resets_at = leggi_limite()
    agenti = carica_agenti()
    candidati = carica_candidati()
    urgenti = carica_urgenti()
    vitali = calcola_vitali(agenti, urgenti)
    stato = carica_stato()
    ora = datetime.now(timezone.utc)

    if not stato["attivo"] and percento >= SOGLIA_PERCENT:
        return entra(percento, resets_at, candidati, vitali, prova, agenti)
    if stato["attivo"] and limite_azzerato(stato, percento, resets_at, ora):
        return esci(percento, stato, agenti, prova)
    if stato["attivo"]:
        return mantieni(stato, candidati, vitali, urgenti, agenti, prova)
    if prova:
        print(f"[PROVA] sotto soglia ({percento:.2f}%): nessuna azione")
    return controlla_coda(stato, agenti, prova)


def timer_attivo() -> bool:
    """Vero se il timer systemd del risparmio e' acceso."""
    esito = subprocess.run(["systemctl", "--user", "is-active", TIMER_RISPARMIO],
                           capture_output=True, text=True, check=False)
    return esito.stdout.strip() == "active"


def verifica() -> int:
    """Controllo esterno (n8n su pk-n8n): timer acceso, risveglio avvenuto, nessuno rimasto fermo.

    Ripara da sola e stampa una riga JSON; exit 1 solo se resta un problema."""
    riparazioni, problemi = [], []
    if not timer_attivo():
        subprocess.run(["systemctl", "--user", "start", TIMER_RISPARMIO], check=False)
        (riparazioni if timer_attivo() else problemi).append("timer_spento")
    stato = carica_stato()
    if stato["attivo"] and stato.get("resets_at"):
        scadenza = datetime.fromisoformat(stato["resets_at"]) + timedelta(minutes=VERIFICA_RITARDO_MINUTI)
        if datetime.now(timezone.utc) > scadenza:
            esito = esegui_giro(False)
            stato = carica_stato()
            (problemi if stato["attivo"] or esito else riparazioni).append("risveglio_in_ritardo")
    if not stato["attivo"]:
        rimasti = [i for i in (stato.get("da_verificare") or [])
                   if carica_agenti().get(i, {}).get("status") in STATI_FERMI]
        if rimasti:
            conferma_stop_vecchi(rimasti, False)
            ripresi, _ = agisci_su_lista(rimasti, "resume", False)
            riparazioni += [f"ripreso:{i}" for i in ripresi]
            problemi += [f"ancora_fermo:{i}" for i in rimasti if i not in ripresi]
    esito = {"ok": not problemi, "attivo": stato["attivo"], "riparazioni": riparazioni, "problemi": problemi}
    registra_evento("verifica", esito)
    print(json.dumps(esito, ensure_ascii=False))
    return 1 if problemi else 0


def mostra_stato() -> int:
    """Stampa stato.json e la percentuale attuale del limite."""
    print(json.dumps(carica_stato(), ensure_ascii=False, indent=2))
    try:
        percento, resets_at = leggi_limite()
    except (urllib.error.URLError, OSError, ValueError, KeyError) as errore:
        print(f"limite non leggibile: {errore}", file=sys.stderr)
        return 1
    print(f"percentuale attuale: {percento:.2f}% reset: {resets_at.isoformat()}")
    return 0


def analizza_argomenti(argomenti: list[str] | None) -> argparse.Namespace:
    """Definisce le opzioni da riga di comando."""
    parser = argparse.ArgumentParser(description="Risparmio energetico Paperclip")
    parser.add_argument("--prova", action="store_true",
                        help="simula: nessuna pausa/ripresa, nessun Telegram, nessun stato")
    parser.add_argument("--stato", action="store_true",
                        help="stampa stato.json e percentuale attuale")
    parser.add_argument("--verifica", action="store_true",
                        help="controllo esterno (n8n): timer, risveglio, agenti rimasti fermi; ripara")
    return parser.parse_args(argomenti)


def main(argomenti: list[str] | None = None) -> int:
    """Punto d'ingresso: 0 se tutto ok, 1 altrimenti."""
    args = analizza_argomenti(argomenti)
    try:
        if args.stato:
            return mostra_stato()
        if args.verifica:
            return verifica()
        return esegui_giro(args.prova)
    except Exception as errore:  # errore generico: nessuno stato modificato prima
        print(f"errore: {type(errore).__name__}: {errore}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
