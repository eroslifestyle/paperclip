"""Fase «ottimo» di misura-sprechi: numero guida giornaliero per perimetro.

Per ogni giorno completo (Europe/Rome) produce metriche `ottimo.*` con ts = 12:00 di
quel giorno ed etichette {perimetro, componente, giorno}, consegnate alla raccolta del
Medico. Le letture Postgres arrivano come `consulta(sql) -> list[dict]` iniettata, così
la logica resta testabile senza rete. Solo libreria standard, più il trasporto di
pk_medico_log per la consegna.
"""
import json
import os
import re
import socket
import sqlite3
import subprocess
import sys
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

FUSO = ZoneInfo("Europe/Rome")
ORA_METRICA = 12
GIORNI_MAX = 29  # il contratto del Medico accetta ts da 30 giorni fa in avanti
ORE_ORFANO = 6
TIMEOUT_REPO_S = 15
PROFONDITA_REPO = 2
RADICE_PROGETTI = "/mnt/nvme2/projects/Progetti"
RADICE_RUN_LOG = os.path.expanduser("~/.paperclip/instances/default/data/run-logs")
CARTELLA_CASI = os.path.expanduser("~/.local/share/pk-misura-sprechi")
PERCORSO_LIBRERIA = ("/mnt/nvme2/projects/Progetti/PragmaKreative/sviluppo/medico/medico/"
                     "produttori/python")
SERVIZIO = "misura-sprechi"
COMPONENTE = "tutto"
NOME_CLIENT_SPOOL = "py-misura-sprechi"
CHIAVE_ROTTA = "_v1"  # uguale a pk_medico_log.trasporto.CHIAVE_ROTTA (controllato nei test)
ROTTA_METRICHE = "metriche"
GRUPPI_ESPERIMENTO = "/mnt/nvme2/projects/Progetti/PaperClip/sviluppo/pk-ops/esperimenti/istruzioni-corte/gruppi.json"
NOMI_GRUPPI = {"prova": "gruppo-prova", "controllo": "gruppo-controllo"}

# Regola della prova: un commento finale è «con prova» se contiene almeno un segnale.
RE_HASH = re.compile(
    r"(?<![0-9A-Za-z_-])(?=[0-9a-f]*\d)(?=[0-9a-f]*[a-f])[0-9a-f]{7,40}(?![0-9A-Za-z_-])")
# Percorsi solo sotto radici di file reali: «/api/issues» è una rotta, non una prova.
RE_PERCORSO = re.compile(
    r"(?<![\w:/.~-])(?:/(?:mnt|home|srv|etc|var|tmp|opt|usr|root)|~)/(?:[\w.-]+/)*[\w.-]+")
# URL esterni: un indirizzo di loopback (API locale) è un riferimento, non un esito.
RE_URL = re.compile(r"https?://(?!(?:127\.\d+\.\d+\.\d+|localhost)[:/])[^\s)>\]\"'`]+")
RE_ESITO = re.compile(r"\b\d+ passed\b|\bPASS\b|\bOK \d+/\d+\b|\bexit 0\b")
# Gli id dei gruppi finiscono in SQL: solo UUID, nessuna eccezione.
RE_UUID = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")

SQL_TOKEN = ("select coalesce(sum(coalesce(input_tokens,0) + coalesce(cached_input_tokens,0) "
             "+ coalesce(output_tokens,0)),0) valore from cost_events "
             "where occurred_at >= to_timestamp({da}) and occurred_at < to_timestamp({a})")
SQL_ERRORI = ("select count(*) valore from heartbeat_runs "
              "where status in ('failed','timed_out') "
              "and started_at >= to_timestamp({da}) and started_at < to_timestamp({a})")
SQL_DONE = ("select i.identifier, i.title titolo, lc.body, "
            "(i.assignee_agent_id is not null or exists("
            "select 1 from heartbeat_runs r where r.issue_id = i.id)) ha_agente, "
            "(select string_agg(r.log_ref, '|' order by r.started_at) from heartbeat_runs r "
            "where r.issue_id = i.id and r.log_store = 'local_file' and r.log_ref <> '') log_refs "
            "from issues i left join lateral (select c.body from issue_comments c "
            "where c.issue_id = i.id and c.author_agent_id is not null "
            "order by c.created_at desc limit 1) lc on true "
            "where i.status = 'done' "
            "and coalesce(i.completed_at, i.updated_at) >= to_timestamp({da}) "
            "and coalesce(i.completed_at, i.updated_at) < to_timestamp({a}){filtro}")
SQL_ORFANI = ("select count(*) valore from issues i where i.status = 'in_progress' "
              "and i.assignee_agent_id is not null and not exists ("
              "select 1 from heartbeat_runs r where r.agent_id = i.assignee_agent_id "
              f"and r.started_at >= now() - interval '{ORE_ORFANO} hours')")
SQL_LEDGER = ("select coalesce(sum(coalesce(input_tokens,0) + coalesce(output_tokens,0) "
              "+ coalesce(cache_read_tokens,0) + coalesce(cache_creation_tokens,0)),0) "
              "from usage_events where source = 'claude_code' and ts >= ? and ts < ?")
# Query per gruppo di agenti: {ids} è la lista SQL già validata da leggi_gruppi.
SQL_TOKEN_GRUPPO = ("select coalesce(sum(coalesce(input_tokens,0) + coalesce(cached_input_tokens,0) "
                    "+ coalesce(output_tokens,0)),0) valore from cost_events "
                    "where agent_id in ({ids}) "
                    "and occurred_at >= to_timestamp({da}) and occurred_at < to_timestamp({a})")
SQL_RUN_GRUPPO = ("select count(*) valore from heartbeat_runs where agent_id in ({ids}) "
                  "and started_at >= to_timestamp({da}) and started_at < to_timestamp({a})")
SQL_ERRORI_GRUPPO = ("select count(*) valore from heartbeat_runs "
                     "where status in ('failed','timed_out') and agent_id in ({ids}) "
                     "and started_at >= to_timestamp({da}) and started_at < to_timestamp({a})")
SQL_BLOCCHI_GRUPPO = ("select count(*) valore from issues "
                      "where created_by_agent_id in ({ids}) and title ilike 'BLOCCO%' "
                      "and created_at >= to_timestamp({da}) and created_at < to_timestamp({a})")


def ha_prova(testo: str) -> bool:
    """Vero se il testo porta una prova: hash git, percorso assoluto, URL o esito di test."""
    return bool(testo) and any(r.search(testo) for r in (RE_HASH, RE_PERCORSO, RE_URL, RE_ESITO))


def righe_prova(righe: list[dict], radice: str = RADICE_RUN_LOG) -> list[dict]:
    """Righe di psql (tutto stringhe, NULL = "") nel formato di prova_fine_run.

    I ticket creati già chiusi dal pannello (nessun agente, nessun commento) diventano
    «registrazione» in classifica, fuori dai risultati.
    I percorsi dei registri restano solo se stanno sotto `radice` (anti path traversal).
    """
    radice_reale = os.path.realpath(radice)
    preparate = []
    for riga in righe:
        percorsi = []
        for ref in (riga.get("log_refs") or "").split("|"):
            if not ref:
                continue
            percorso = os.path.realpath(os.path.join(radice_reale, ref))
            if os.path.commonpath([radice_reale, percorso]) == radice_reale:
                percorsi.append(percorso)
        preparate.append({
            "identifier": riga.get("identifier", ""),
            "titolo": riga.get("titolo") or "",
            "body": riga.get("body") or None,
            "ha_agente": riga.get("ha_agente") in ("t", True),
            "log_paths": percorsi,
        })
    return preparate


def finestra_giorno(giorno: date) -> tuple[int, int]:
    """Epoch [inizio, fine) del giorno locale Europe/Rome, ora legale inclusa."""
    inizio = datetime(giorno.year, giorno.month, giorno.day, tzinfo=FUSO)
    return int(inizio.timestamp()), int((inizio + timedelta(days=1)).timestamp())


def ts_metrica(giorno: date) -> datetime:
    """Mezzogiorno locale del giorno: il ts con cui la metrica entra nel Medico."""
    return datetime(giorno.year, giorno.month, giorno.day, ORA_METRICA, tzinfo=FUSO)


def giorni_completi(quanti: int, oggi: date) -> list[date]:
    """I `quanti` giorni completi che precedono oggi, dal più recente."""
    return [oggi - timedelta(days=i) for i in range(1, quanti + 1)]


def _intero(righe: list[dict]) -> int:
    """Valore numerico della prima riga di una query a una colonna (NULL = 0)."""
    return int(float(next(iter(righe[0].values())) or 0)) if righe else 0


def misure_paperclip(consulta, giorno: date, completo: bool = False) -> dict[str, float]:
    """Token, errori e classi della prova di fine run (prova_fine_run) nel giorno.

    Haiku e HHEM partono solo con `completo`; senza, la classifica resta locale.
    """
    da, a = finestra_giorno(giorno)
    token = _intero(consulta(SQL_TOKEN.format(da=da, a=a)))
    errori = _intero(consulta(SQL_ERRORI.format(da=da, a=a)))
    try:
        # Import dentro la funzione: prova_fine_run importa da ottimo (import circolare).
        from prova_fine_run import chiama_haiku_cli, valuta_giorno
        righe = righe_prova(consulta(SQL_DONE.format(da=da, a=a, filtro="")))
        metriche, casi = valuta_giorno(
            righe, token,
            chiama_haiku=chiama_haiku_cli if completo else None,
            campione_hhem=10 if completo else 0)
        if completo:  # un file al giorno, anche vuoto: serve alla revisione a mano del 26/12
            scrivi_casi(giorno, metriche, casi)
    except Exception as errore:
        # Un guasto della prova non deve far perdere token ed errori del giorno.
        _avvisa(f"prova_fine_run {giorno}: {errore}")
        return {"token": token, "errori": errori}
    return {"token": token, "errori": errori, **metriche}


def leggi_gruppi(percorso: str = GRUPPI_ESPERIMENTO) -> dict[str, list[str]] | None:
    """Id degli agenti per gruppo dell'esperimento; None se il file manca.

    Ogni id deve essere un UUID: finisce in SQL, la regex è la protezione dall'iniezione.
    """
    if not os.path.exists(percorso):
        return None
    with open(percorso, encoding="utf-8") as file_gruppi:
        dati = json.load(file_gruppi)
    gruppi: dict[str, list[str]] = {}
    for chiave, nome in NOMI_GRUPPI.items():
        ids = []
        for voce in dati.get(chiave, []):
            id_agente = voce.get("id") if isinstance(voce, dict) else None
            if not isinstance(id_agente, str) or not RE_UUID.fullmatch(id_agente):
                raise ValueError(f"id non UUID nel gruppo {nome}: {id_agente!r}")
            ids.append(id_agente)
        gruppi[nome] = ids
    return gruppi


def misure_gruppi(consulta, giorno: date,
                  gruppi: dict[str, list[str]]) -> dict[str, dict[str, float]]:
    """Token, run, errori, blocchi e classi di prova per gruppo nel giorno. Mai Haiku né HHEM."""
    # Import dentro la funzione: prova_fine_run importa da ottimo (import circolare).
    from prova_fine_run import valuta_giorno
    da, a = finestra_giorno(giorno)
    risultato: dict[str, dict[str, float]] = {}
    for nome, ids in gruppi.items():
        if not ids:  # `in ()` non è SQL valido: un gruppo vuoto non ha misure
            continue
        lista = ",".join("'%s'" % id_agente for id_agente in ids)
        token = _intero(consulta(SQL_TOKEN_GRUPPO.format(da=da, a=a, ids=lista)))
        run = _intero(consulta(SQL_RUN_GRUPPO.format(da=da, a=a, ids=lista)))
        errori = _intero(consulta(SQL_ERRORI_GRUPPO.format(da=da, a=a, ids=lista)))
        blocchi = _intero(consulta(SQL_BLOCCHI_GRUPPO.format(da=da, a=a, ids=lista)))
        righe = righe_prova(consulta(SQL_DONE.format(
            da=da, a=a, filtro=f" and i.assignee_agent_id in ({lista})")))
        metriche, _casi = valuta_giorno(righe, token, chiama_haiku=None, campione_hhem=0)
        risultato[nome] = {"token": token, "run": run, "errori": errori, "blocchi": blocchi,
                           **metriche}
    return risultato


def _righe_gruppi(consulta, quanti: int, oggi: date, host: str, inviato: str) -> list[dict]:
    """Righe per gruppo dei giorni completi. Ogni guasto viene avvisato e non ferma la fase."""
    try:
        gruppi = leggi_gruppi(GRUPPI_ESPERIMENTO)
    except Exception as errore:  # file corrotto o id non UUID
        _avvisa(f"gruppi esperimento: {errore}")
        return []
    if gruppi is None:
        return []
    righe: list[dict] = []
    for giorno in giorni_completi(quanti, oggi):
        try:
            per_gruppo = misure_gruppi(consulta, giorno, gruppi)
        except Exception as errore:
            _avvisa(f"gruppi {giorno}: {errore}")
            continue
        for nome, misure in per_gruppo.items():
            righe.extend(righe_metriche(giorno, "paperclip", misure, host, inviato,
                                        componente=nome))
    return righe


def scrivi_casi(giorno: date, metriche: dict, casi: list[dict],
                cartella: str = CARTELLA_CASI) -> str:
    """Salva metriche e casi del giorno in JSON, con scrittura atomica e permessi 0600."""
    os.makedirs(cartella, mode=0o700, exist_ok=True)
    percorso = os.path.join(cartella, f"ottimo-casi-{giorno.isoformat()}.json")
    temporaneo = f"{percorso}.{os.getpid()}.tmp"
    contenuto = json.dumps({"giorno": giorno.isoformat(), "metriche": metriche, "casi": casi},
                           ensure_ascii=False, indent=1)
    descrittore = os.open(temporaneo, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        with os.fdopen(descrittore, "w", encoding="utf-8") as file_casi:
            file_casi.write(contenuto)
        os.replace(temporaneo, percorso)
    except OSError:
        try:
            os.unlink(temporaneo)
        except FileNotFoundError:
            pass
        raise
    return percorso


def misura_orfani(consulta) -> int:
    """Issue in_progress con agente assegnato e nessun run dell'agente nelle ultime ORE_ORFANO ore."""
    return _intero(consulta(SQL_ORFANI))


def token_claude_code(percorso_ledger: str, giorno: date) -> int:
    """Token delle sessioni Claude Code (source=claude_code) nel giorno, dal ledger in sola lettura."""
    da, a = finestra_giorno(giorno)
    db = sqlite3.connect(f"file:{percorso_ledger}?mode=ro", uri=True)
    try:
        riga = db.execute(SQL_LEDGER, (da, a)).fetchone()
    finally:
        db.close()
    return int(riga[0] or 0)


def trova_repo(radice: str, profondita: int = PROFONDITA_REPO) -> list[str]:
    """Cartelle con .git fino a `profondita` livelli sotto radice, senza link simbolici."""
    trovati: list[str] = []
    try:
        with os.scandir(radice) as voci:
            elenco = [v for v in voci if v.is_dir(follow_symlinks=False)
                      and not v.name.startswith(".")]
    except OSError:
        return trovati
    for voce in elenco:
        if os.path.exists(os.path.join(voce.path, ".git")):
            trovati.append(voce.path)
        elif profondita > 1:
            trovati.extend(trova_repo(voce.path, profondita - 1))
    return trovati


def commit_del_giorno(repo: str, giorno: date) -> set[str]:
    """Hash dei commit dei rami locali (non dei remoti a monte) con data di commit nel giorno."""
    inizio = datetime(giorno.year, giorno.month, giorno.day, tzinfo=FUSO)
    fine = inizio + timedelta(days=1) - timedelta(seconds=1)
    esito = subprocess.run(
        ["git", "-C", repo, "log", "--branches", "--format=%H",
         f"--since={inizio.isoformat()}", f"--until={fine.isoformat()}"],
        capture_output=True, text=True, timeout=TIMEOUT_REPO_S, check=True)
    return {riga.strip() for riga in esito.stdout.splitlines() if riga.strip()}


def misura_commit(giorno: date) -> tuple[int, list[str]]:
    """Commit distinti del giorno sotto RADICE_PROGETTI (worktree dello stesso repo contati una
    volta); restituisce anche i repo falliti."""
    visti: set[str] = set()
    falliti: list[str] = []
    for repo in trova_repo(RADICE_PROGETTI):
        try:
            visti |= commit_del_giorno(repo, giorno)
        except (subprocess.SubprocessError, OSError):
            falliti.append(repo)
    return len(visti), falliti


def misure_claude_code(percorso_ledger: str, giorno: date) -> dict[str, float]:
    """Token dal ledger e commit dai repo; i commit si omettono se un repo non si è letto."""
    commit, falliti = misura_commit(giorno)
    misure: dict[str, float] = {"token": token_claude_code(percorso_ledger, giorno)}
    if falliti:
        _avvisa(f"claude-code {giorno}: repo non letti {falliti}, risultati esclusi")
    else:
        misure["risultati_verificati"] = commit
    return misure


def ora_invio() -> str:
    """Istante del giro di invio in UTC, ISO 8601 con Z (etichetta `inviato`)."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def righe_metriche(giorno: date, perimetro: str, misure: dict[str, float], host: str,
                   inviato: str, componente: str = COMPONENTE) -> list[dict]:
    """Righe nel formato di POST /v1/metriche, con ts esplicito a mezzogiorno locale."""
    ts = ts_metrica(giorno).isoformat(timespec="seconds")
    etichette = {"perimetro": perimetro, "componente": componente, "giorno": giorno.isoformat(),
                 "inviato": inviato}
    return [{CHIAVE_ROTTA: ROTTA_METRICHE, "ts": ts, "host": host, "servizio": SERVIZIO,
             "nome": f"ottimo.{nome}", "valore": float(valore),
             "unita": "token" if nome.endswith("token") else "conteggio",
             "etichette": dict(etichette)}
            for nome, valore in misure.items()]


def trasporto_medico():
    """Trasporto della libreria del Medico (come crea_trasporto), senza thread, con nome dedicato."""
    if PERCORSO_LIBRERIA not in sys.path:
        sys.path.insert(0, PERCORSO_LIBRERIA)
    from pk_medico_log import SOCK_INOLTRO, URL_RACCOLTA, _spool_dir, _token
    from pk_medico_log.trasporto import Trasporto
    # Su leobox il token del Medico e' quello del ponte (vault pk-medico). Lo tolgo dall'ambiente
    # e lo passo solo al trasporto, così nessun processo figlio lo eredita.
    ponte = os.environ.pop("MEDICO_TOKEN_LEOBOX_PONTE", None)
    token = _token() or ponte
    sock = os.environ.get("PK_MEDICO_SOCK", SOCK_INOLTRO)
    url = os.environ.get("PK_MEDICO_URL") or (URL_RACCOLTA if token else None)
    return Trasporto(sock=sock if os.path.exists(sock) else None, url=url, token=token,
                     spool_dir=_spool_dir(), nome=NOME_CLIENT_SPOOL, avvia=False)


def consegna(righe: list[dict], prova: bool) -> None:
    """Con prova stampa le righe JSON; altrimenti le mette nel trasporto e le svuota subito."""
    if prova:
        for riga in righe:
            print(json.dumps(riga, ensure_ascii=False, sort_keys=True))
        return
    trasp = trasporto_medico()
    if not (trasp.sock or trasp.url):
        _avvisa("nessun canale verso il Medico (token o socket assenti): righe nello spool")
    for riga in righe:
        trasp.metti(riga)
    trasp.svuota()
    if trasp.scartati:
        _avvisa(f"{trasp.scartati} righe scartate dal trasporto")


def _avvisa(messaggio: str) -> None:
    print(f"ottimo: {messaggio}", file=sys.stderr)


def misure_giorno(consulta, percorso_ledger: str, giorno: date,
                  completo: bool = False) -> dict[str, dict[str, float]]:
    """Misure dei due perimetri per un giorno; se uno fallisce l'altro prosegue."""
    risultato: dict[str, dict[str, float]] = {}
    for nome, calcola in (("paperclip", lambda: misure_paperclip(consulta, giorno, completo)),
                          ("claude-code", lambda: misure_claude_code(percorso_ledger, giorno))):
        try:
            risultato[nome] = calcola()
        except Exception as errore:  # la fase non deve fermarsi per un perimetro
            _avvisa(f"{nome} {giorno}: {errore}")
    return risultato


def esegui_fase(consulta, percorso_ledger: str, quanti: int, prova: bool, adesso: datetime) -> int:
    """Calcola e consegna le righe ottimo dei giorni completi e gli orfani di oggi (dopo le 12)."""
    oggi = adesso.astimezone(FUSO).date()
    host = socket.gethostname()
    inviato = ora_invio()  # uguale per tutte le righe di questo giro
    righe: list[dict] = []
    ieri = giorni_completi(1, oggi)[0]
    for giorno in giorni_completi(quanti, oggi):
        # Haiku e HHEM solo per ieri e mai in prova (costo dentro il tetto del 2%).
        completo = giorno == ieri and not prova
        for perimetro, misure in misure_giorno(consulta, percorso_ledger, giorno,
                                               completo=completo).items():
            righe.extend(righe_metriche(giorno, perimetro, misure, host, inviato))
    righe.extend(_righe_gruppi(consulta, quanti, oggi, host, inviato))
    if adesso >= ts_metrica(oggi):
        try:
            orfani = misura_orfani(consulta)
            righe.extend(righe_metriche(oggi, "paperclip", {"orfani": orfani}, host, inviato))
        except Exception as errore:
            _avvisa(f"orfani {oggi}: {errore}")
    else:
        _avvisa("orfani non emessi prima delle 12:00 (il ts cadrebbe nel futuro)")
    consegna(righe, prova)
    return len(righe)
