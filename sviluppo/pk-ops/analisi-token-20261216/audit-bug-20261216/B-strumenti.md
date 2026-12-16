# Audit bug B — strumenti token (16/12/2026, sola lettura)

Ambito: `controllo-stato-fine-run.py` (CSF), `~/.claude/scripts/sentinella-token.py` (SEN), `controllo-token.py`, unit systemd, `pq.sh`.
Nessuna modifica fatta. CSF eseguito solo con `--a-secco`. Query DB solo SELECT via `pq.sh`.

## Bug certi

### B1 — ALTA — CSF: tipo A quasi tutto falso positivo (181 casi, 99 su ticket già `done`)
File: `controllo-stato-fine-run.py:31-54` (SQL_A).
Prova: `--a-secco` → `A=181 B=36 totale=217`. Distribuzione per stato attuale del ticket (stessa query SQL_A + `i.status`):
```
done|99|43|99        (righe | ticket distinti | stato cambiato DOPO il run)
in_progress|48|20|16
blocked|19|15|11
in_review|14|...|0
cancelled|2|2|2
```
Cause: (a) conta per RUN, non per ticket (KRE-20874 compare 5 volte); (b) un run intermedio senza cambio stato viene segnalato anche se un run successivo (o una persona) ha poi chiuso il ticket; (c) ticket già `blocked/in_review` dove il commento dice «resta blocked» (es. KRE-1170) non hanno bisogno di cambio stato; (d) la regex `fatto` prende anche «NON fatto» (KRE-20322: «invio NON fatto»).
Effetto: ticket giornaliero ad AutomationEngineer con ~200 casi da rivedere a mano = costo token opposto allo scopo.
Correzione (ultimo run per ticket, solo ticket ancora aperti senza stato esplicito):
```sql
WITH r AS (
  SELECT DISTINCT ON (issue_id) id, agent_id, issue_id, finished_at FROM heartbeat_runs
  WHERE status = 'succeeded' AND issue_id IS NOT NULL
    AND finished_at > now() - interval '24 hours'
  ORDER BY issue_id, finished_at DESC
), c AS ( ... come ora, ma regex lavoro con esclusione negazioni:
    AND cm.body !~* '\m(non|nessun\w*)\s+(\w+\s+)?(fatto|inviat|creat|completat)' ... )
SELECT ... FROM c JOIN issues i ON i.id = c.issue_id ...
WHERE i.status IN ('todo', 'in_progress') {FILTRO_TITOLO}
  AND NOT EXISTS (SELECT 1 FROM activity_log l
     WHERE l.entity_id = c.issue_id::text AND l.action = 'issue.updated'
       AND l.details->'changes'->'status' IS NOT NULL
       AND l.created_at >= c.finished_at - interval '1 hour')  -- cambio stato nel run o dopo
```

### B2 — ALTA — CSF: idempotenza rotta, il titolo contiene il numero di casi
File: `controllo-stato-fine-run.py:120-124`.
Prova: `titolo = f"Controllo stato fine run {oggi}: {len(casi)} casi"`; confronto `i["title"] == titolo`. Un secondo giro nello stesso giorno con conteggio diverso (rilancio manuale, retry) apre un secondo ticket. Inoltre ogni giorno se ne apre uno nuovo anche se quello di ieri è ancora aperto (accumulo).
Correzione: idempotenza su prefisso e via DB (la password c'è già):
```python
PREFISSO = "Controllo stato fine run"
def ticket_aperto(password):
    return interroga(f"SELECT identifier FROM issues WHERE title LIKE '{PREFISSO} %' "
                     "AND status NOT IN ('done','cancelled') LIMIT 1", password)
# in apri_ticket: if ticket_aperto(password): commenta sul ticket esistente (POST /issues/{id}/comments) e return
```

### B3 — MEDIA — CSF: il ticket del controllo non è escluso dal controllo stesso
File: `controllo-stato-fine-run.py:29`.
Prova: `FILTRO_TITOLO` esclude solo `[Custode]%` e `BLOCCO:%`; i run di AutomationEngineer sul ticket «Controllo stato fine run …» (commenti con «aggiornat/corrett…») rientrano nel giorno dopo.
Correzione: `FILTRO_TITOLO = "AND i.title NOT LIKE '[Custode]%' AND i.title NOT LIKE 'BLOCCO:%' AND i.title NOT LIKE 'Controllo stato fine run %'"`.

### B4 — MEDIA — CSF: lista API troncata a 1000, `limit=2000` ignorato
File: `controllo-stato-fine-run.py:121`.
Prova: `curl ...issues?status=...&limit=2000` → lista di 1000 elementi, header `X-Paperclip-Has-More: true`, `X-Paperclip-Limit: 1000`; dist `services/issues.js:121 ISSUE_LIST_MAX_LIMIT = 1000`; ticket nei 5 stati = 23965. Oggi regge solo perché l'ordine è per aggiornamento recente; un ticket del giorno non toccato può uscire dalla pagina.
Correzione: usare il controllo DB di B2 (niente GET lista).

### B5 — BASSA — CSF: `heartbeat_runs.status = 'queued'` non esiste
File: `controllo-stato-fine-run.py:62-63`.
Prova: `select status,count(*) from heartbeat_runs` → solo running/timed_out/succeeded/failed/cancelled/interrupted. Le code stanno in `agent_wakeup_requests` (`queued 3`, `claimed 3`). Oggi 0 dei 36 casi B ha un risveglio in coda (verificato su payload), quindi impatto nullo adesso.
Correzione: aggiungere
```sql
AND NOT EXISTS (SELECT 1 FROM agent_wakeup_requests w
  WHERE w.agent_id = i.assignee_agent_id AND w.status IN ('queued','claimed','deferred_issue_execution')
    AND w.payload::text LIKE '%' || i.id::text || '%')
```
e `GROUP BY i.id, i.identifier, a.name` (c'è 1 ticket con `identifier` NULL: raggrupperebbe insieme i NULL).

### B6 — ALTA — SEN: `psql()` ignora il returncode → DB giù o PGPASSWORD vuota = silenzio
File: `sentinella-token.py:67-71`.
Prova: `env -i PATH=/usr/bin:/bin PGPASSWORD= psql ... -c "select 1"` → `fe_sendauth: no password supplied`, `rc=2`; con password errata `rc=2`. `psql()` legge solo `stdout` (vuoto) → `[]`: spariscono le metriche `paperclip.*` e il controllo loop (`controlla()` riga 142) senza nessun allarme né exit≠0. Con `os.environ.get("PGPASSWORD", "")` un drop-in rotto non si nota mai.
Correzione:
```python
def psql(query):
    pw = os.environ.get("PGPASSWORD")
    if not pw:
        raise SystemExit("PGPASSWORD assente: avviare con secret run paperclip-db")
    out = subprocess.run([PSQL, "-X", "-w", "-v", "ON_ERROR_STOP=1", "-h", "127.0.0.1", "-p", "54329",
                          "-U", "paperclip", "-d", "paperclip", "-tA", "-F", "\t", "-c", query],
                         capture_output=True, text=True, timeout=60,
                         env={"PGPASSWORD": pw, "PATH": "/usr/bin:/bin"})
    if out.returncode != 0:
        raise RuntimeError(f"psql rc={out.returncode}: {out.stderr.strip()[-200:]}")
    return [r.split("\t") for r in out.stdout.splitlines() if r.strip()]
```
(oppure, per non perdere il giro: catturare in `conta/controlla` e aggiungere problema `("alta","db_illeggibile",...)`). `-w` evita anche il prompt su /dev/tty se lanciata a mano senza secret run.

### B7 — ALTA — SEN: allarmi con 4+ voci rifiutati dal notificatore ma segnati come «avvisati»
File: `sentinella-token.py:209-226` e `:260-264`.
Prova: `check_format()` di `notifica-fondatore.py` (caricato in sola lettura) sul messaggio della sentinella:
```
1 ''   3 ''   4 '7 righe (max 6, KRE-3550): ...'   6 '9 righe (max 6, KRE-3550): ...'
```
Journal: `dic 15 15:07:14 ... avviso Telegram NON inviato: ERRORE: formato messaggio rifiutato: 7 righe (max 6 ...`. In `stato.json` tre chiavi `spreco_*` hanno lo stesso orario (16/12 17:07): al prossimo giro utile (23:07) basta un problema in più per superare 3 voci. Dopo un aggiornamento Paperclip le riparazioni sono 4+1 righe da sole → avviso SEMPRE scartato. Anche se scartato: `visti[p[1]] = ora` lo zittisce 6 h, ed exit 0 (niente OnFailure).
Correzione:
```python
voci = [f"• {'🔴' if g == 'alta' else '🟠'} {t}" for g, _, t in nuovi] + [f"• 🔧 {r}" for r in riparazioni]
if len(voci) > 3:
    voci = voci[:2] + [f"• altri {len(voci) - 2} punti nel report"]
righe = ["[Organizzazione · Sentinella token]", ""] + voci + [...]
...
return r.returncode == 0          # avvisa() ritorna esito
# main: inviato = avvisa(...); if not prova and inviato: segna visti; if not inviato: return 1
```

### B8 — ALTA — SEN: `ripara()` riavvia Paperclip anche se la patch non è stata applicata → riavvio ogni ora
File: `sentinella-token.py:194-201`.
Prova: `fatte.append(...)` avviene a prescindere da `r.returncode`; `if fatte:` → `systemctl --user restart paperclipai.service`. Gli script patch rispondono `ERRORE: punto di patch assente/non unico` (rc 1) quando un aggiornamento cambia l'ancora (`paperclip-patch-cronologia-corta.py`, `-sveglia-corta.py`, `debounce-risvegli.py:74-76`). Il marcatore resta assente → ogni ora: script fallito + riavvio Paperclip (run in corso interrotti; memoria «pausa + riavvio = agenti in pausing»). Caso latente in più: `debounce-risvegli.py` considera applicata con `MARKER = "pk-debounce-risvegli:inizio"`, la sentinella cerca `pkLentoMs`: una versione vecchia del blocco senza pkLentoMs → script «gia' applicata» rc 0, marcatore mai presente → riavvio orario.
Correzione:
```python
for script, mark, rel in PATCH:
    if any(k == f"patch_{mark}" for _, k, _ in problemi):
        r = subprocess.run([sys.executable, "-I", os.path.join(H, ".claude/scripts", script)],
                           capture_output=True, text=True, timeout=60)
        f = os.path.join(os.path.realpath(os.path.join(H, ".paperclip/cli/current")), rel)
        ok = r.returncode == 0 and mark in open(f, encoding="utf-8").read()
        fatte.append(f"{'riapplicata' if ok else 'NON riapplicata'} {mark}")
        da_riavviare |= ok
if da_riavviare and not run_attivi():   # select count(*) from heartbeat_runs where status='running'
    subprocess.run(["systemctl", "--user", "restart", "paperclipai.service"], timeout=360, check=False)
```
e marcatore della debounce = `"pk-debounce-risvegli:inizio"` (o lo stesso controllo `--check` dello script).

### B9 — MEDIA — SEN: timeout del restart (120 s) < TimeoutStopSec di paperclipai (5 min)
File: `sentinella-token.py:200`.
Prova: `systemctl --user show paperclipai.service -p TimeoutStopUSec` → `TimeoutStopUSec=5min`. Se lo stop dura > 120 s: `subprocess.TimeoutExpired` non gestita → sentinella in errore, `stato.json` non salvato, avviso riparazione non inviato.
Correzione: `subprocess.run([...,"restart","--no-block","paperclipai.service"], timeout=30, check=False)` oppure `timeout=360` dentro try/except.

### B10 — MEDIA — SEN: le patch nuove del 16/12 non sono sorvegliate né riparate
File: `sentinella-token.py:47-57`.
Prova: marcatori nel dist corrente: `acpx-engine/execute.js` → `pk-avvio-leggero` (2); `heartbeat/queue.js` → `pk-nessuna-azione` (2), `pkLentoMs` (3); `heartbeat/pk-filtro-risvegli.js` → `pk-nessuna-azione`. La lista PATCH ha solo cronologia-corta, sveglia-corta, blocchi-una-volta, debounce. Rischio di sovrascrittura: NESSUNO — gli script patch fanno inserimenti testuali con controllo marcatore (non ripristinano backup `.prima-*`/`.bak-*`), quindi non cancellano pk-nessuna-azione/pk-avvio-leggero. Rischio reale: dopo un aggiornamento la sentinella rimette 4 patch su 7+, riavvia e Paperclip gira senza filtro risvegli/avvio leggero/blocchi-per-cliente, senza allarme.
Correzione: aggiungere solo controllo (niente riparazione automatica finché non esiste uno script idempotente):
```python
SOLO_CONTROLLO = [("pk-nessuna-azione", "node_modules/@paperclipai/server/dist/services/heartbeat/queue.js"),
                  ("pk-avvio-leggero", "node_modules/@paperclipai/adapter-utils/dist/acpx-engine/execute.js"),
                  ("pk-filtro-risvegli:inizio", "node_modules/@paperclipai/server/dist/services/heartbeat/queue.js")]
# in controlla(): file assente o marcatore assente → ("alta", f"patch_{mark}", ...) ; ripara() le salta (non sono in PATCH)
```

### B11 — MEDIA — SEN: file patch assente = nessun allarme
File: `sentinella-token.py:140`.
Prova: `if os.path.exists(f) and mark not in ...`: se un aggiornamento sposta/rinomina il file, la condizione è falsa e la patch risulta «a posto».
Correzione: `if not os.path.exists(f) or mark not in open(f, encoding="utf-8").read():` (testo «file assente» distinto).

## Sospetti / minori

- B12 — BASSA — SEN `avvisa()` riga 224 e `ripara()` riga 196: `env={**os.environ}` / env ereditato passano `PGPASSWORD` al notificatore Telegram, agli script patch e a `systemctl`. Correzione: `env={k: v for k, v in os.environ.items() if k != "PGPASSWORD"} | {"HOME": H}`.
- B13 — BASSA — SEN `attivo()` riga 83: `subprocess.run` senza `timeout` (systemctl bloccato = sentinella appesa fino a TimeoutStartSec 600 s). Correzione: `timeout=15`.
- B14 — BASSA — SEN chiave `loop_` vuota in `stato.json` (ticket con `identifier` NULL): testo allarme « (agente): N run». Correzione: `coalesce(i.identifier, i.id::text)`.
- B15 — BASSA — SEN `ripara()` usa `"python3"` dal PATH: sotto systemd funziona (/usr/bin), ma `sys.executable` è più robusto.
- B16 — BASSA — CSF timer senza `Persistent=true`: se leobox è spenta/sospesa alle 08:20 il controllo salta il giorno (la finestra 24 h non recupera). Correzione: `Persistent=true` nel `.timer`.
- B17 — BASSA — CSF `api()` riga 115: `HTTPError/URLError` non gestiti → traceback, exit 1 → OnFailure (comportamento accettabile), ma il rapporto è già scritto e non c'è ritentativo. Riga 111-112: `__import__("os")` inutile (os già importato).
- B18 — BASSA — CSF/SEN query senza filtro `company_id` (esiste la company ErosDegrande con 2 ticket): un caso di quella company finirebbe nel ticket di PragmaKreative.
- B19 — (non verificato) — CSF POST `/companies/{id}/issues` senza `PAPERCLIP_API_KEY`: la GET senza autenticazione risponde 200 (local_trusted), la POST non è stata provata per non scrivere.

## Verificato OK
- Drop-in `10-secret.conf` corretti: `ExecStart=` azzerato e rilanciato via `secret run paperclip-db`; `secret run` usa `os.execvpe` (exit code propagato, ~/.local/bin/secret:476). Journal 21:15 del 16/12: `secret[...]: indicatori 24 · problemi 4 ... riparazioni 0`.
- Fuso orario: tutte le finestre usano `now()` su `timestamptz` → nessun problema CET/UTC; l'output è in `+01`. `D.date.today()` locale coerente col timer.
- `-F "\t"` in Python è un TAB reale, coerente con `split("\t")`; CSF traduce TAB/CR nel testo.
- `controllo-token.py`: nessun accesso Postgres; solo SQLite in sola lettura (`mode=ro`); nessun effetto a import (argparse solo in `main()`).
- `pq.sh`: `exec secret run paperclip-db -- psql ...`, nessuna password in chiaro; non passa `-X`/`-w` (minore).
- Cartella OUT `marketing/agenzia/report-token` esiste; entrambi i timer `enabled`, prossimo CSF 17/12 08:20.
