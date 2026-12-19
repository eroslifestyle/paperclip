#!/usr/bin/env python3
"""Misura gli sprechi di token degli agenti Paperclip e confronta prima e dopo le correzioni.

Solo libreria standard. La password Postgres arriva da PGPASSWORD
(lo script gira sotto `secret run paperclip-db`), mai scritta nel codice.
Output: JSON in ~/.local/share/pk-misura-sprechi/, report HTML, avviso Telegram.
"""
import argparse
import csv
import html
import io
import json
import os
import re
import sqlite3
import statistics
import subprocess
import sys
import time
from collections import defaultdict
from datetime import datetime

# KRE-25532: la porta si legge da PGPORT (default 54329); oggi Postgres ascolta su 54330.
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


PSQL = ["/opt/metasploit-framework/embedded/bin/psql", "-h", "127.0.0.1", "-p", os.environ.get("PGPORT") or porta_pg_paperclip(),
        "-U", "paperclip", "-d", "paperclip", "-q"]
LEDGER = "/mnt/nvme2/projects/Progetti/token-ledger/ledger.db"
DIR_MISURA = "/mnt/nvme2/projects/Progetti/PaperClip/sviluppo/pk-ops/misura-sprechi"
REPORT_HTML = os.path.join(DIR_MISURA, "report.html")
DIR_STATO = os.path.expanduser("~/.local/share/pk-misura-sprechi")
FILE_BASE = os.path.join(DIR_STATO, "base.json")
FILE_ULTIMA = os.path.join(DIR_STATO, "ultima.json")
FILE_STORICO = os.path.join(DIR_STATO, "storico.jsonl")
FILE_ATTESE = os.path.expanduser("~/.local/share/pk-attese-clienti/stato.json")

# Con python3 -I la cartella dello script non entra nel path: la aggiungo prima di importare ottimo.
if DIR_MISURA not in sys.path:
    sys.path.insert(0, DIR_MISURA)
try:  # un guasto di ottimo.py non deve fermare la misura principale
    import ottimo  # noqa: E402  fase ottimo (numero guida giornaliero), sta accanto a questo file
    ERRORE_OTTIMO = None
except Exception as errore_import:  # noqa: BLE001
    ottimo, ERRORE_OTTIMO = None, errore_import
GIORNI_MAX_OTTIMO = ottimo.GIORNI_MAX if ottimo else 1

BASE_INIZIO = (2026, 12, 11, 11, 0)
BASE_FINE = (2026, 12, 14, 11, 0)
ATTIVAZIONE = (2026, 12, 14, 11, 22)
SECONDI_ORA = 3600
SECONDI_GIORNO = 86400
ORE_MINIME_CONFRONTO = 6  # sotto le 6 ore di dati il confronto è rumore: niente peggioramenti
MARGINE_PRIMA_S = 5
MARGINE_DOPO_S = 30
SOGLIA_RAVVICINATI_S = 300
SOGLIA_PEGGIORAMENTO = 0.10
TOP_COLPEVOLI = 5
PESO_CACHE_READ = 0.1
PESO_CACHE_WRITE = 1.25
PESO_OUTPUT = 5
SCALA_K = 1000
SCALA_M = 1_000_000
BATCH_SESSIONI = 500

TELEGRAM_SECRET = "/home/mrxxx/.local/bin/secret"
TELEGRAM_DISPATCHER = "telegram-dispatcher"
TELEGRAM_CHAT_ID = "-1004324164275"
TELEGRAM_THREAD_ID = "8564"
TELEGRAM_SCRIPT = ("/mnt/nvme2/projects/Progetti/PragmaKreative/marketing/libreria/"
                   "strumenti/notifica-fondatore.py")
TELEGRAM_TIMEOUT_S = 120

CATEGORIE_QUOTA = ("avvio_freddo", "nessuna_azione", "riparazioni", "blocchi_risolti",
                   "eco_boss", "ravvicinati", "falliti")

# Copiate da attese-clienti.py (righe 49-56): non modificare senza allineare quel file.
RE_ATTESA_INVARIATA = re.compile(
    r"^\W*(\*\*)?(nessuna (azione|novit|modific|nuova)|nessun (cambi|aggiorn|nuovo|intervento)"
    r"|niente di nuovo|stato invariato|invariato|nulla da fare|no(thing)? (new|action|change)"
    r"|no-op|resta (in|`)|il ticket resta|ticket resta|confermo (lo stato|che)"
    r"|già (gestit|registrat|chius))",
    re.IGNORECASE,
)
RE_PRIMI_80 = re.compile(r"nessuna azione|KRE-\d+ resta", re.IGNORECASE)


def epoch_locale(tupla):
    """Converte (anno, mese, giorno, ora, minuto) locale in epoch."""
    anno, mese, giorno, ora, minuto = tupla
    return int(time.mktime((anno, mese, giorno, ora, minuto, 0, 0, 0, -1)))


def iso(epoch):
    return datetime.fromtimestamp(epoch).strftime("%Y-%m-%d %H:%M")


def esc(testo):
    return html.escape(str(testo), quote=True)


def q(sql):
    """Esegue una query via psql in CSV; la password viene solo dall'ambiente."""
    if "PGPASSWORD" not in os.environ:
        raise RuntimeError("PGPASSWORD assente: lanciare con `secret run paperclip-db`")
    comando = PSQL + ["-c", f"COPY ({sql}) TO STDOUT WITH CSV HEADER"]
    esito = subprocess.run(comando, capture_output=True, text=True,
                           env=os.environ.copy(), check=True)
    return list(csv.DictReader(io.StringIO(esito.stdout)))


def scrivi_atomico(percorso, testo):
    """Scrive su file temporaneo e sostituisce atomicamente."""
    os.makedirs(os.path.dirname(percorso), exist_ok=True)
    temporaneo = f"{percorso}.{os.getpid()}.tmp"
    with open(temporaneo, "w", encoding="utf-8") as f:
        f.write(testo)
        f.flush()
        os.fsync(f.fileno())
    os.replace(temporaneo, percorso)


def sql_run(da, a):
    return f"""
select r.id, r.agent_id, a.name agent, r.issue_id, i.identifier, r.status,
  extract(epoch from r.started_at)::bigint t0,
  extract(epoch from coalesce(r.finished_at, now()))::bigint t1,
  r.session_id_before sb, r.session_id_after sa,
  coalesce(w.reason, r.trigger_detail) reason,
  w.requested_by_actor_type chi, w.payload->>'commentId' comment_id,
  ac.author_agent_id autore_agent, ac.author_type autore_tipo, length(ac.body) len_sveglia,
  pc.primo primo_commento
from heartbeat_runs r
join agents a on a.id = r.agent_id
left join issues i on i.id = r.issue_id
left join agent_wakeup_requests w on w.id = r.wakeup_request_id
left join issue_comments ac on ac.id::text = w.payload->>'commentId'
left join lateral (select left(c.body, 200) primo from issue_comments c
                   where c.created_by_run_id = r.id order by c.created_at limit 1) pc on true
where r.started_at is not null
  and r.started_at >= to_timestamp({da}) and r.started_at < to_timestamp({a})"""


def carica_eventi(sessioni):
    """Legge dal ledger (sola lettura) gli eventi Claude Code per sessione."""
    per_sess = defaultdict(list)
    lista = sorted(sessioni)
    db = sqlite3.connect(f"file:{LEDGER}?mode=ro", uri=True)
    try:
        for inizio in range(0, len(lista), BATCH_SESSIONI):
            blocco = lista[inizio:inizio + BATCH_SESSIONI]
            segnaposto = ",".join("?" * len(blocco))
            righe = db.execute(
                "select session_id, ts, input_tokens, output_tokens, cache_read_tokens, "
                "cache_creation_tokens from usage_events where source='claude_code' "
                f"and session_id in ({segnaposto}) order by ts", blocco)
            for sessione, ts, inp, out, cr, cw in righe:
                per_sess[sessione].append((ts, inp or 0, out or 0, cr or 0, cw or 0))
    finally:
        db.close()
    return per_sess


def eq_evento(evento):
    _, inp, out, cr, cw = evento
    return inp + PESO_CACHE_READ * cr + PESO_CACHE_WRITE * cw + PESO_OUTPUT * out


def misura_eventi(run, eventi):
    run["req"] = len(eventi)
    run["eq"] = sum(eq_evento(e) for e in eventi)
    run["boot_eq"] = eq_evento(eventi[0]) if eventi else 0.0


def assegna_token(runs, per_sess):
    """Assegna a ogni run gli eventi della sessione nella sua finestra, senza doppioni."""
    usati = set()
    for run in sorted(runs, key=lambda x: x["t0"]):
        inizio = run["t0"] - MARGINE_PRIMA_S
        fine = run["t1"] + MARGINE_DOPO_S
        eventi = [e for e in per_sess.get(run["sa"], [])
                  if inizio <= e[0] <= fine and id(e) not in usati]
        usati.update(id(e) for e in eventi)
        misura_eventi(run, eventi)


def estrai_run(da, a):
    """Estrae i run che iniziano tra da e a (epoch) con token assegnati dal ledger."""
    runs = q(sql_run(da, a))
    for run in runs:
        run["t0"] = int(run["t0"])
        run["t1"] = int(run["t1"])
        run["primo_commento"] = run["primo_commento"] or ""
    per_sess = carica_eventi({r["sa"] for r in runs if r["sa"]})
    assegna_token(runs, per_sess)
    return runs


def marca_ravvicinati(runs):
    """Un run è ravvicinato se parte entro SOGLIA dalla fine del precedente stesso agente+ticket."""
    ultima_fine = {}
    for run in sorted(runs, key=lambda x: x["t0"]):
        chiave = (run["agent_id"], run["issue_id"])
        run["ravvicinato"] = bool(run["issue_id"]) and chiave in ultima_fine and \
            run["t0"] - ultima_fine[chiave] < SOGLIA_RAVVICINATI_S
        ultima_fine[chiave] = max(ultima_fine.get(chiave, 0), run["t1"])


def e_nessuna_azione(run):
    if run["status"] != "succeeded":
        return False
    primo = run["primo_commento"]
    if not primo:
        return True
    return bool(RE_ATTESA_INVARIATA.search(primo) or RE_PRIMI_80.search(primo))


def eq_run(run):
    return run["eq"]


def boot_run(run):
    return run["boot_eq"]


def categorie_run():
    """Nome categoria -> (predicato sul run, valore sommato)."""
    return {
        "avvio_freddo": (lambda r: True, boot_run),
        "nessuna_azione": (e_nessuna_azione, eq_run),
        "riparazioni": (lambda r: r["reason"] == "issue_disposition_repair", eq_run),
        "blocchi_risolti": (lambda r: r["reason"] == "issue_blockers_resolved", eq_run),
        "eco_boss": (lambda r: r["agent"] == "Boss" and r["chi"] == "agent"
                     and r["reason"] in ("issue_commented", "issue_assigned"), eq_run),
        "ravvicinati": (lambda r: r["ravvicinato"], eq_run),
        "falliti": (lambda r: r["status"] == "failed", eq_run),
    }


def riepiloga(runs, predicato, valore, tot_eq, durata_s):
    scelti = [r for r in runs if predicato(r)]
    somma = sum(valore(r) for r in scelti)
    top = sorted(scelti, key=valore, reverse=True)[:TOP_COLPEVOLI]
    return {
        "run": len(scelti),
        "eq": somma,
        "quota": somma / tot_eq if tot_eq else 0.0,
        "eq_24h": somma * SECONDI_GIORNO / durata_s,
        "run_24h": len(scelti) * SECONDI_GIORNO / durata_s,
        "colpevoli": [{"agente": r["agent"], "ticket": r["identifier"] or "",
                       "run": r["id"], "eq": valore(r)} for r in top],
    }


def conta_risvegli_doppi(da, a):
    """Risvegli issue_blockers_resolved meno coppie distinte (issue, blocker ordinati)."""
    sql = f"""with w as (
  select payload->>'issueId' iss,
    (select string_agg(x, ',' order by x)
     from jsonb_array_elements_text(coalesce(payload->'blockerIssueIds', '[]'::jsonb)) x) bl
  from agent_wakeup_requests
  where reason = 'issue_blockers_resolved'
    and created_at >= to_timestamp({da}) and created_at < to_timestamp({a}))
select count(*) - (select count(*) from (select distinct iss, bl from w) z) doppi from w"""
    righe = q(sql)
    return int(float(list(righe[0].values())[0] or 0)) if righe else 0


def calcola_finestra(da, a):
    durata = max(a - da, 1)
    runs = [r for r in estrai_run(da, a) if r["req"] > 0]
    marca_ravvicinati(runs)
    tot = sum(r["eq"] for r in runs)
    cats = {nome: riepiloga(runs, pred, val, tot, durata)
            for nome, (pred, val) in categorie_run().items()}
    cats["totale"] = riepiloga(runs, lambda r: True, eq_run, tot, durata)
    cats["totale"]["quota"] = 1.0 if tot else 0.0
    doppi = conta_risvegli_doppi(da, a)
    medio = tot / len(runs) if runs else 0.0
    mediano = statistics.median(r["eq"] for r in runs) if runs else 0.0
    return {
        "finestra": {"da": iso(da), "a": iso(a), "ore": round(durata / SECONDI_ORA, 1)},
        "run": len(runs),
        "eq_totale": tot,
        "eq_per_run": medio,
        "eq_per_run_K": medio / SCALA_K,
        "mediana_per_run_K": mediano / SCALA_K,
        "eq_24h": tot * SECONDI_GIORNO / durata,
        "run_24h": len(runs) * SECONDI_GIORNO / durata,
        "risvegli_doppi": doppi,
        "risvegli_doppi_24h": doppi * SECONDI_GIORNO / durata,
        "categorie": cats,
    }


def carica_base(ricalcola):
    """La base si calcola una volta sola e si rilegge da disco."""
    if not ricalcola and os.path.exists(FILE_BASE):
        with open(FILE_BASE, encoding="utf-8") as f:
            return json.load(f)
    base = calcola_finestra(epoch_locale(BASE_INIZIO), epoch_locale(BASE_FINE))
    scrivi_atomico(FILE_BASE, json.dumps(base, ensure_ascii=False, indent=2))
    return base


def leggi_attese():
    """Snapshot attuale dello stato di attese-clienti (non dipende dalla finestra)."""
    if not os.path.exists(FILE_ATTESE):
        return {"presente": False, "solleciti": 0, "cancellati": 0, "riprese": 0}
    with open(FILE_ATTESE, encoding="utf-8") as f:
        dati = json.load(f)
    return {"presente": True,
            "solleciti": len(dati.get("solleciti", {})),
            "cancellati": len(dati.get("cancellati", {})),
            "riprese": len(dati.get("riprese", {}))}


def metriche_piatte(calc):
    metriche = {f"sprechi.{nome}_quota": calc["categorie"][nome]["quota"]
                for nome in CATEGORIE_QUOTA}
    metriche["sprechi.eq_per_run_K"] = calc["eq_per_run_K"]
    metriche["sprechi.eq_24h_M"] = calc["eq_24h"] / SCALA_M
    metriche["sprechi.risvegli_doppi_24h"] = calc["risvegli_doppi_24h"]
    metriche["sprechi.run_24h"] = calc["run_24h"]
    return metriche


def variazione(base, dopo):
    return (dopo - base) / base if base else None


def peggiora(base, dopo):
    if base <= 0:
        return dopo > 0
    return dopo > base * (1 + SOGLIA_PEGGIORAMENTO)


def calcola_peggioramenti(base, dopo):
    lista = []
    for nome in CATEGORIE_QUOTA:
        bq = base["categorie"][nome]["quota"]
        dq = dopo["categorie"][nome]["quota"]
        if peggiora(bq, dq):
            lista.append({"categoria": nome, "base_quota": bq, "dopo_quota": dq,
                          "colpevoli": dopo["categorie"][nome]["colpevoli"]})
    be, de = base["eq_per_run"], dopo["eq_per_run"]
    if peggiora(be, de):
        lista.append({"categoria": "eq_per_run", "base_quota": be, "dopo_quota": de,
                      "colpevoli": dopo["categorie"]["totale"]["colpevoli"]})
    return lista


def pct(valore):
    return f"{valore * 100:.1f}%"


def fmt_var(base, dopo):
    var = variazione(base, dopo)
    return "n.d." if var is None else f"{var * 100:+.0f}%"


def testo_telegram(ultima):
    """Max 6 righe (regola KRE-3550 di notifica-fondatore): una riga di sintesi, il dettaglio sta nel report."""
    base, dopo = ultima["base"], ultima["dopo"]
    peg = [p["categoria"] for p in ultima["peggioramenti"]]
    be, de = base["eq_per_run"], dopo["eq_per_run"]
    stato = ("🔴 peggiorate: " + ", ".join(peg)) if peg else "nessuna categoria peggiorata"
    sintesi = (f"Ultime {ultima['finestra']['ore']} h: token per run {be / 1e3:.0f}K → {de / 1e3:.0f}K "
               f"({fmt_var(be, de)}), {stato}. KRE-23720")
    return "\n".join(["[Organizzazione · Misura sprechi Paperclip]", "", sintesi, "",
                      f"Report: {REPORT_HTML}",
                      "Serve da te: guardare i punti 🔴" if peg else "Serve da te: niente"])


def avvisa(testo, prova):
    if prova:
        print(testo)
        return
    subprocess.run(
        [TELEGRAM_SECRET, "run", TELEGRAM_DISPATCHER, "--", "env",
         f"TELEGRAM_CHAT_ID={TELEGRAM_CHAT_ID}", f"TELEGRAM_THREAD_ID={TELEGRAM_THREAD_ID}",
         "python3", "-I", TELEGRAM_SCRIPT, "--ticket", "KRE-23720", "--testo", testo, "--testo-semplice"],
        env={**os.environ, "HOME": "/home/mrxxx"}, capture_output=True,
        timeout=TELEGRAM_TIMEOUT_S, check=True)


def verdetto_frase(ultima):
    base, dopo = ultima["base"], ultima["dopo"]
    var = variazione(base["eq_per_run"], dopo["eq_per_run"])
    if var is None:
        return "Dati insufficienti per confrontare token per run."
    if var < 0:
        return (f"−{abs(var) * 100:.0f}% di token per run rispetto a prima delle correzioni "
                f"({dopo['run']} run nelle ultime {dopo['finestra']['ore']} h)")
    return (f"+{var * 100:.0f}% di token per run rispetto a prima delle correzioni "
            f"({dopo['run']} run nelle ultime {dopo['finestra']['ore']} h)")


CSS_REPORT = """
body{font-family:system-ui,sans-serif;margin:0;padding:12px;background:#f7f7f5;color:#222;line-height:1.4}
h1{font-size:1.4em}h2{font-size:1.15em;margin-top:1.6em;border-bottom:1px solid #ccc;padding-bottom:4px}
.verdetto{font-size:1.1em;font-weight:bold;background:#fff;border-left:5px solid #2a7;padding:10px}
.cat{background:#fff;padding:8px;margin:8px 0;border-radius:6px}
.riga{display:flex;align-items:center;gap:6px;font-size:.9em;margin-top:4px}
.riga span{width:52px}
.traccia{flex:1;background:#e5e5e5;height:12px;border-radius:6px;overflow:hidden}
.traccia i{display:block;height:100%;background:#48a}
.dopo .traccia i{background:#e84}
table{width:100%;border-collapse:collapse;font-size:.85em;background:#fff}
@media(max-width:480px){table{font-size:.68em;table-layout:fixed}th,td{padding:3px 2px!important;overflow-wrap:anywhere}}
th,td{border:1px solid #ddd;padding:4px 6px;text-align:left}
.peg{color:#c00;font-weight:bold}
@media(min-width:700px){body{max-width:1100px;margin:0 auto;padding:24px}}
"""


def sezione_barre(base, dopo):
    pezzi = ["<h2>Quote per categoria (quota su eq totale)</h2>"]
    for nome in CATEGORIE_QUOTA:
        bq = base["categorie"][nome]["quota"]
        dq = dopo["categorie"][nome]["quota"]
        pezzi.append(
            f'<div class="cat"><b>{esc(nome)}</b>'
            f'<div class="riga"><span>prima</span><div class="traccia">'
            f'<i style="width:{min(bq, 1) * 100:.1f}%"></i></div><span>{pct(bq)}</span></div>'
            f'<div class="riga dopo"><span>dopo</span><div class="traccia">'
            f'<i style="width:{min(dq, 1) * 100:.1f}%"></i></div><span>{pct(dq)}</span></div>'
            "</div>")
    return "\n".join(pezzi)


def riga_tabella(nome, base_cat, dopo_cat, peg):
    bq, dq = base_cat["quota"], dopo_cat["quota"]
    classe = ' class="peg"' if nome in peg else ""
    return (f"<tr><td>{esc(nome)}</td><td>{base_cat['run']}</td><td>{dopo_cat['run']}</td>"
            f"<td>{pct(bq)}</td><td>{pct(dq)}</td><td{classe}>{fmt_var(bq, dq)}</td>"
            f"<td>{base_cat['eq_24h']:,.0f}</td><td>{dopo_cat['eq_24h']:,.0f}</td></tr>")


def sezione_tabella(base, dopo, peg):
    righe = ["<h2>Prima e dopo</h2><table><tr><th>Categoria</th><th>Run prima</th>"
             "<th>Run dopo</th><th>Quota prima</th><th>Quota dopo</th><th>Variazione</th>"
             "<th>Eq/24h prima</th><th>Eq/24h dopo</th></tr>"]
    for nome in ("totale",) + CATEGORIE_QUOTA:
        righe.append(riga_tabella(nome, base["categorie"][nome], dopo["categorie"][nome], peg))
    be, de = base["eq_per_run"], dopo["eq_per_run"]
    righe.append(f"<tr><td>eq per run</td><td colspan=\"2\">{be:,.0f} → {de:,.0f}</td>"
                 f"<td colspan=\"4\">variazione {fmt_var(be, de)}</td><td></td></tr>")
    righe.append("</table>")
    return "\n".join(righe)


def sezione_colpevoli(dopo):
    righe = ["<h2>Colpevoli (dopo)</h2><table><tr><th>Categoria</th><th>Agente</th>"
             "<th>Ticket</th><th>Token eq</th></tr>"]
    for nome in CATEGORIE_QUOTA:
        for c in dopo["categorie"][nome]["colpevoli"]:
            righe.append(f"<tr><td>{esc(nome)}</td><td>{esc(c['agente'])}</td>"
                         f"<td>{esc(c['ticket'])}</td>"
                         f"<td>{c['eq']:,.0f}</td></tr>")
    righe.append("</table>")
    return "\n".join(righe)


def sezione_fonti(ultima):
    base, dopo, att = ultima["base"]["finestra"], ultima["dopo"]["finestra"], ultima["attese_clienti"]
    punti = [
        "Postgres (sola lettura): heartbeat_runs, agents, issues, agent_wakeup_requests, issue_comments.",
        "Ledger SQLite in sola lettura: usage_events con source=claude_code.",
        "eq = input + 0.1 × cache_read + 1.25 × cache_write + 5 × output; boot_eq = eq della prima richiesta.",
        f"Assegnazione: evento nella finestra del run (t0-{MARGINE_PRIMA_S} s, t1+{MARGINE_DOPO_S} s), usato una sola volta.",
        f"Base: {base['da']} → {base['a']} (72 h, calcolata una volta). Dopo: {dopo['da']} → {dopo['a']}.",
        "Le prime ore dopo le correzioni sono poche: confronto indicativo.",
        f"Ravvicinati: stesso agente e ticket, partenza a meno di {SOGLIA_RAVVICINATI_S} s dalla fine del precedente.",
        "nessuna_azione: status succeeded e primo commento assente o conforme alle regex di attese-clienti.py.",
        f"Attese clienti (snapshot attuale): solleciti {att['solleciti']}, cancellati {att['cancellati']}, riprese {att['riprese']}.",
        f"Generato: {esc(ultima['ts'])}.",
    ]
    corpo = "".join(f"<li>{esc(p)}</li>" for p in punti)
    return f"<h2>Fonti e limiti</h2><ul>{corpo}</ul>"


def costruisci_html(ultima):
    peg = {p["categoria"] for p in ultima["peggioramenti"]}
    return "\n".join([
        '<!DOCTYPE html><html lang="it"><head><meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width,initial-scale=1">',
        "<title>Misura sprechi Paperclip</title>",
        f"<style>{CSS_REPORT}</style></head><body>",
        "<h1>Misura sprechi Paperclip</h1>",
        f'<p class="verdetto">{esc(verdetto_frase(ultima))}</p>',
        sezione_barre(ultima["base"], ultima["dopo"]),
        sezione_tabella(ultima["base"], ultima["dopo"], peg),
        sezione_colpevoli(ultima["dopo"]),
        sezione_fonti(ultima),
        "</body></html>",
    ])


def parse_args(argv):
    parser = argparse.ArgumentParser(description="Misura sprechi token Paperclip.")
    parser.add_argument("--prova", action="store_true",
                        help="calcola e scrive tutto, ma stampa il Telegram invece di inviarlo")
    parser.add_argument("--ricalcola-base", action="store_true",
                        help="ricalcola la finestra base anche se base.json esiste")
    parser.add_argument("--ottimo-giorni", type=int, default=1, metavar="N",
                        help=f"fase ottimo: quanti giorni completi (1-{GIORNI_MAX_OTTIMO}, default 1 = ieri)")
    parser.add_argument("--ottimo-prova", action="store_true",
                        help="fase ottimo: stampa le righe JSON senza inviare; implica --solo-ottimo")
    parser.add_argument("--solo-ottimo", action="store_true",
                        help="esegue solo la fase ottimo (niente report, niente Telegram)")
    args = parser.parse_args(argv)
    if not 1 <= args.ottimo_giorni <= GIORNI_MAX_OTTIMO:
        parser.error(f"--ottimo-giorni deve essere tra 1 e {GIORNI_MAX_OTTIMO}")
    return args


def fase_ottimo(args):
    """Fase ottimo: un errore qui non ferma il resto, ma torna False (exit 1 a fine giro)."""
    if ottimo is None:
        print(f"ottimo: fase saltata, import fallito: {ERRORE_OTTIMO}", file=sys.stderr)
        return False
    try:  # con --prova (Telegram stampato) anche le righe del Medico si stampano e non partono
        ottimo.esegui_fase(q, LEDGER, args.ottimo_giorni, args.ottimo_prova or args.prova,
                           datetime.now(ottimo.FUSO))
        return True
    except Exception as errore:  # la fase non fa fallire la misura
        print(f"ottimo: fase saltata: {errore}", file=sys.stderr)
        return False


def main(argv=None):
    args = parse_args(argv)
    if args.ottimo_prova:
        args.solo_ottimo = True  # la prova non invia nulla: niente Telegram, niente file di stato
    esito = 0 if fase_ottimo(args) else 1
    if args.solo_ottimo:
        return esito
    os.makedirs(DIR_STATO, exist_ok=True)
    base = carica_base(args.ricalcola_base)
    adesso = int(time.time())
    da_dopo = max(adesso - SECONDI_GIORNO, epoch_locale(ATTIVAZIONE))
    dopo = calcola_finestra(da_dopo, adesso)
    ultima = {
        "ts": datetime.now().astimezone().isoformat(timespec="seconds"),
        "finestra": {"da": dopo["finestra"]["da"], "a": dopo["finestra"]["a"],
                     "ore": dopo["finestra"]["ore"]},
        "base": base,
        "dopo": dopo,
        "attese_clienti": leggi_attese(),
        "metriche": metriche_piatte(dopo),
        "peggioramenti": calcola_peggioramenti(base, dopo) if dopo["finestra"]["ore"] >= ORE_MINIME_CONFRONTO else [],
    }
    scrivi_atomico(FILE_ULTIMA, json.dumps(ultima, ensure_ascii=False, indent=2))
    riga_storico = json.dumps({"ts": ultima["ts"], "metriche": ultima["metriche"]},
                              ensure_ascii=False)
    with open(FILE_STORICO, "a", encoding="utf-8") as f:
        f.write(riga_storico + "\n")
    scrivi_atomico(REPORT_HTML, costruisci_html(ultima))
    avvisa(testo_telegram(ultima), args.prova)
    return esito


if __name__ == "__main__":
    raise SystemExit(main())
