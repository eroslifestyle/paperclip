# A — Audit delle patch sul dist di Paperclip (16/12/2026), sola lettura

Base: `/home/mrxxx/.paperclip/cli/installs/npm/2026.1202.0/node_modules/@paperclipai/`
Abbreviazioni: `HB = server/dist/services/heartbeat`, `AX = adapter-utils/dist/acpx-engine`.

## Cosa ho controllato

- Ho confrontato ogni file con il suo backup:
  - `HB/pk-filtro-risvegli.js` contro `*.prima-nessunaazione-20261216`: aggiunte le righe 148-165, cioè `pkDecidiNessunaAzione`.
  - `HB/queue.js` contro `*.prima-nessunaazione-20261216`: cambiato l'import alla riga 4, aggiunto `id` nella query della riga 1982, aggiunto il blocco delle righe 2036-2044.
  - `AX/execute.js` contro `*.prima-avvio-leggero-20261216`: aggiunto il blocco delle righe 2467-2481.
  - Drop-in `80-filtro-risvegli.conf` contro `.prima-KRE24601`: in `PK_WAKE_FILTRO_REASON` ora ci sono anche `issue_execution_promoted`, `issue_disposition_repair`, `issue_reopened_via_comment` e `issue_assigned`.
- `node --check` è passato su tutti e 3 i file (output: `OK ...`).
- Ho eseguito le funzioni pure con `node --input-type=module`; i risultati sono nei bug qui sotto.
- Il servizio è attivo dal `2026-12-16 19:55:10 CET` (18:55:10Z) e non si è mai riavviato (`NRestarts=0`). Nel journal, dalle 11:00, ci sono 0 righe `pk-filtro-risvegli: errore`.
- Log: `~/.local/state/pk/filtro-risvegli.jsonl` ha 6.626 righe (2,28 MB). Il modo `1` è attivo dalle 11:11Z. Le righe con motivo «nessuna azione» sono 16 (15 `issue_disposition_repair` e 1 `issue_execution_promoted`), tutte dopo il riavvio.

---

## BUG CERTI

### A1 — CRITICO: il risveglio scartato si trasforma subito in un run di retry o di recupero, quindi il risparmio sparisce
- **Dove**: `HB/queue.js:2050-2053`. Lì `cancelRunInternal(... errorCode "pk_filtro_nessuna_novita")` chiude il run come `cancelled`. Il codice base lo tratta come un errore e accoda un retry.
- **Prova**: ogni run di retry ha `heartbeat_runs.retry_of_run_id` uguale al run scartato. Il conteggio dal DB (tutte le scarti) dà:
  ```
  issue_commented|18|10        (totale scarti | con retry)
  issue_disposition_repair|16|13
  issue_children_completed|7|1
  issue_continuation_needed|3|1
  [Custode] KRE-24740 ...|1|1
  issue_blocker_stalled|261|0
  ```
  - I retry nascono con reason `transient_failure_retry` (`retryReason:"transient_failure"`), `issue_recovery_action_restored` o `issue_assignment_recovery`, e partono da 0,3 a 3,8 s dopo lo scarto. Nessuna di queste reason viene filtrata.
  - Dal riavvio delle 18:55Z: 20 scarti (`blocker_stalled` escluso) hanno prodotto 14 retry riusciti, con 436.580 input token e 3,15 USD.
  - Esempio di loop, ticket KRE-24695 (`a22d739c`): ogni `issue_disposition_repair` scartato è seguito da un `issue_recovery_action_restored` 1,5-3,8 minuti dopo. Il retry esegue il modello, che riscrive «Nessuna azione: ...»; arriva un nuovo disposition_repair e viene di nuovo scartato. Il giro si è ripetuto 4 volte in 16 minuti (dalle 20:14 alle 20:30, ora locale).
- **Causa nel core**: non verificato quale ramo di `services/heartbeat/retries.js` o del recupero tratti `pk_filtro_*` come guasto transitorio.
- **Correzione proposta**:
  1. Togliere subito `issue_disposition_repair` dal filtro (rimuoverlo da `PK_WAKE_FILTRO_REASON` nel drop-in 80): oggi produce solo retry.
  2. Interrompere la catena in `queue.js`. Il blocco va subito dopo `if (pkRun.invocationSource !== "automation" || !pkRun.wakeupRequestId) continue;`:
  ```js
  if (pkRun.retryOfRunId) {
      const [pkPadre] = await db.select({ errorCode: heartbeatRuns.errorCode }).from(heartbeatRuns).where(eq(heartbeatRuns.id, pkRun.retryOfRunId)).limit(1);
      if (String(pkPadre?.errorCode ?? "").startsWith("pk_filtro")) {
          pkEsito = { scarta: true, motivo: "retry di un risveglio già scartato dal filtro" };
          // poi stesso percorso di registro + deferredCancellations
      }
  }
  ```
  (Va dichiarato `let pkEsito` prima di questo blocco.) Un rischio non è verificato: anche il retry, una volta cancellato, potrebbe generare un altro retry. Va guardato `scheduled_retry_attempt` per capire se c'è un tetto.

### A2 — ALTO: «nessuna azione» scarta anche i risvegli chiesti da un utente
- **Dove**: `HB/pk-filtro-risvegli.js:153-158`. `PK_EVENTI_VERI` non contiene «richiesta utente», il motivo che `pkDecidiFiltro`, `pkDecidiPasso` e `pkDecidiAttesa` restituiscono quando `actor === "user"`. Inoltre `pkDecidiNessunaAzione` non riceve `actor`.
- **Prova con node**:
  ```
  user promoted: {"scarta":true,"motivo":"ultimo run: nessuna azione, nessun commento di persone dopo"}
  ```
  **Prova nel DB**: il run `6e255644-830d-4089-8d72-4c50d28879a0` ha wake `requested_by_actor_type=user`, `manualUserWake:true`, `actorId:"local-board"` e testo «[Custode] KRE-24740 senza prossima mossa ... Scegli una delle tre». È stato scartato alle 20:02:20Z con motivo «ultimo run: nessuna azione». 1 s dopo è partito comunque `issue_assignment_recovery`, cioè il caso A1. Negli ultimi 2 giorni ci sono stati 121 wake `issue_execution_promoted` con attore `user`, tutti esposti a questo bug.
- **Correzione**:
  ```js
  // pk-filtro-risvegli.js, prima riga di pkDecidiNessunaAzione
  if (f.actor === "user") return null;
  // e aggiungere "richiesta utente" a PK_EVENTI_VERI
  // queue.js:2040 → passare actor: pkWake.actor
  ```

### A3 — ALTO: `issue_execution_promoted` perde la reason originale e viene scartato per costruzione
- **Dove**: `modules/wake-queue/adapters/postgres.js:475` sovrascrive `agent_wakeup_requests.reason = "issue_execution_promoted"`. In `HB/queue.js:1978-1980,1993,2011,2035` il filtro decide in base a `pkWake.reason`. Quindi:
  - (a) non valgono più le eccezioni per reason: `PK_FILTRO_MAI` (che contiene `issue_blockers_resolved` e `issue_commented`), `issue_assigned` e le regole Passo e Attesa;
  - (b) si finisce in `pkDecidiFiltro`, che guarda i commenti e gli aggiornamenti avvenuti **dopo** la fine dell'ultimo run. Un wake promosso però nasce da un evento accaduto **durante** quel run, quindi la regola dà sempre «nessuna novità».
- **Prova con node**: `promoted blockers: {"scarta":true,"motivo":"nessuna novità dall'ultimo run concluso"}`.
  **Prova nel DB**:
  - run `3f2770e1` con `context_snapshot.wakeReason = issue_blockers_resolved` (che per progetto non va mai filtrato), scartato alle 19:49:49Z;
  - run `cd57508e` con `wakeReason = chat_task_completed`, scartato alle 18:55:09Z.
  In entrambi i casi un run equivalente è ripartito pochi minuti dopo.
- **Correzione**:
  - Subito: togliere `issue_execution_promoted` da `PK_WAKE_FILTRO_REASON` nel drop-in 80.
  - In modo strutturale, in queue.js dopo la riga 1978:
  ```js
  const pkReasonEff = pkWake.reason === "issue_execution_promoted"
      ? (pkWake.payload?._paperclipWakeContext?.wakeReason ?? pkRun.contextSnapshot?.wakeReason ?? null)
      : pkWake.reason;
  if (!pkReasonEff || !/^[a-z_]+$/.test(pkReasonEff)) continue; // testo libero (custode) = non filtrabile
  ```
  `pkReasonEff` va poi usato al posto di `pkWake.reason` nelle righe 1980-2047. Per i wake promossi va comunque saltato `pkDecidiFiltro` (cioè `continue` se `pkWake.reason === "issue_execution_promoted"` e si cadrebbe nel ramo `else`).

### A4 — ALTO: un commento umano scritto mentre l'ultimo run girava non protegge dallo scarto
- **Dove**: `HB/queue.js:2039`. `gt(issueComments.createdAt, pkUltimoFinito)` conta solo i commenti umani **dopo la fine** del run. Un commento di Eros arrivato mentre il run lavorava, che il run potrebbe non aver letto, viene messo in attesa, poi promosso, conta 0 e il wake viene scartato se il run ha scritto «nessuna azione».
- **Prova**: la logica è certa dal codice. Il caso 6e255644 mostra la stessa finestra: il wake è stato creato alle 20:38:35 ora locale, l'ultimo run è finito alle 21:02:17 ora locale e quindi ha contato 0. Non ho verificato se a quel wake fosse legato un commento.
- **Correzione**: contare dall'inizio del run, non dalla fine.
  ```js
  // riga 1982: aggiungere startedAt: heartbeatRuns.startedAt alla select
  gt(issueComments.createdAt, pkUltimo.startedAt ?? pkUltimoFinito)
  ```

### A5 — MEDIO: la regex «nessuna azione» scatta anche su run che hanno lavorato davvero
- **Dove**: `HB/pk-filtro-risvegli.js:152,161-162`. La regex non è ancorata e basta che uno qualsiasi dei commenti del run la contenga (`some`).
- **Prova nel DB (ultimi 3 giorni)**: 694 commenti di run contengono la regex e 292 di questi non la hanno all'inizio. Estratti letterali di run che hanno lavorato:
  - «nessun autofix registrato, nessuna azione su soldi, invii o dati.»
  - «Nessuna azione sul 9224 né sui servizi.»
  - «Nessuna azione sul ticket altrui: non riassegno né invio al cliente»
  - «Creator: consegna infrastruttura ... (nessuna azione fisica).»
  - «DMARC ... nessuna azione. Segnata letta e registrata in registro.md»
- **Correzione**:
  ```js
  export const PK_NESSUNA_AZIONE_RE = /^\s*(?:\*\*)?\s*(?:nessuna azione|niente da fare|nulla da fare|nessuna novit\S*)(?!\s+(?:su|sul|sulla|sui|verso|da parte|fisic))/i;
  // e in pkDecidiNessunaAzione: tutti i commenti del run devono essere «nessuna azione»
  if (corpi.length === 0 || !corpi.every((b) => PK_NESSUNA_AZIONE_RE.test(String(b ?? "")))) return null;
  ```

### A6 — MEDIO: dopo un «nessuna azione» il monitor e gli altri risvegli automatici vengono scartati senza scadenza
- **Dove**: `HB/pk-filtro-risvegli.js:154-164`. `"monitor: passa"`, `"nessuna attesa tipizzata"` e `"fuori regola"` non sono in `PK_EVENTI_VERI` e non c'è un limite di tempo. Il monitor che l'agente si è programmato da solo («quando il job finisce mi riporta su») verrebbe scartato finché una persona non commenta.
- **Prova con node**: `monitor: {"scarta":true,...}`, con corpo «Fatto X. Nessuna azione su soldi, invii o dati.». Nel log non ho ancora visto casi `issue_monitor_due` scartati: 0 righe.
- **Correzione**:
  ```js
  if (f.reason === "issue_monitor_due") return null;
  if (f.ultimoRunFinito && Date.now() - new Date(f.ultimoRunFinito).getTime() > 6 * 3600_000) return null; // passare ultimoRunFinito da queue.js
  ```

### A7 — MEDIO: come «ultimo run» viene preso anche un run cancellato dal filtro
- **Dove**: `HB/queue.js:1982`. Lo stato `cancelled` è incluso, quindi dopo uno scarto il riferimento diventa il run appena cancellato: senza commenti, con `finishedAt` uguale al momento della cancellazione. Le conseguenze:
  - (a) `pkDecidiNessunaAzione` non scatta più per il risveglio successivo, quindi il comportamento si alterna;
  - (b) la finestra di `pkDecidiFiltro` («commenti nuovi», «ticket aggiornato») si sposta in avanti e ignora quello che è successo tra la fine del run vero e la cancellazione.
- **Prova**: incrociando il log con `finished_at` dei run cancellati (stesso agente e ticket), in modo `1` ci sono 348 decisioni su 411 con `ultimoRunFinito` uguale al `finished_at` di un run cancellato.
- **Correzione** (riga 1982, nel `and(...)`):
  ```js
  sql `coalesce(${heartbeatRuns.errorCode}, '') not like 'pk_filtro%'`, sql `${heartbeatRuns.startedAt} is not null`
  ```

### A8 — MEDIO (patch KRE-24601, interagisce): per `issue_commented` la regola Attesa annulla la regola Passo e scarta ordini e solleciti
- **Dove**: `HB/queue.js:2031-2032`. Se `pkDecidiPasso` dice «commento con domanda o ordine» (regex ampia: SOLLECITO, SERVE, VERIFICA…), subito dopo `pkDecidiAttesa` applica la regex stretta per i bot (`pk-filtro-risvegli.js:118`: solo `@`, `💬` o parole d'ordine a inizio riga) e scarta. C'è un secondo difetto: `\bBLOCCO\b` non riconosce «BLOCCANTE».
- **Prova** (log più commento nel DB):
  ```
  14:40:02Z commento di bot/sistema solo informativo <- Sollecito da Segreteria (riepilogo passaggi KRE-24664): scaduto ... Serve consegn…  (x4)
  16:49:59Z commento di bot/sistema solo informativo <- Boss: Eros (TG 2205) vuole l'esito dell'app Meta …
  17:43:14Z commento solo informativo <- Revisione 3/3 (KRE-24260) ...: DIFETTO BLOCCANTE video …
  ```
- **Correzione**:
  ```js
  // queue.js:2031 → applicare Attesa solo se Passo non ha già riconosciuto un ordine
  if (!pkEsito.scarta && pkWake.reason === "issue_commented" && pkEsito.motivo !== "commento con domanda o ordine")
  // pk-filtro-risvegli.js:15 → BLOCC\w*|DIFETT\w*|SOLLECIT\w*|VUOLE  al posto di BLOCCO/SOLLECITO
  ```

### A9 — BASSO: righe doppie nel log e doppia cancellazione per una race
- **Dove**: `HB/pk-filtro-risvegli.js:99-107`. Il ricordo della decisione si salva solo dopo l'`await appendFile`, quindi due passate di claim in parallelo superano entrambe il controllo. Lo stesso run entra 2 volte in `deferredCancellations`.
- **Prova**: in modo `1` ci sono 101 run su 310 registrati 2 volte, a 100-300 ms di distanza, con lo stesso motivo (es. `11:58:26.967Z` e `11:58:27.090Z`). Ogni statistica fatta contando le righe del log è quindi gonfiata. Non ho verificato l'effetto della doppia `cancelRunInternal`.
- **Correzione**: chiamare `pkMemorizzaDecisione(record.runId, firma);` **prima** di `await mkdir(...)`. In queue.js, saltare il run se `pkDaScartare` lo contiene già, con un Set a livello di modulo che conserva gli id già cancellati per circa 60 s.

### A10 — BASSO: `PK_AVVIO_LEGGERO_MESSAGGI` viene sempre ignorato
- **Dove**: `AX/execute.js:2473` usa `asNumber(process.env..., 8)`. `asNumber` (`adapter-utils/dist/server-utils.js:199-201`) restituisce il fallback se il valore non è di tipo `number`, e una variabile d'ambiente è sempre una stringa, quindi vale sempre 8. Oggi il drop-in imposta 8, per cui non ci sono effetti visibili. In più, se un giorno si passasse un numero, 0 darebbe `slice(-0)` = tutti i messaggi.
- **Correzione**:
  ```js
  const pkMaxRaw = Number.parseInt(process.env.PK_AVVIO_LEGGERO_MESSAGGI ?? "", 10);
  const pkMax = Number.isFinite(pkMaxRaw) && pkMaxRaw > 0 ? pkMaxRaw : 8;
  ```

### A11 — MEDIO: l'avvio leggero accorcia lo storico ma il prompt dice ancora «History is complete»
- **Dove**: `AX/execute.js:2474-2478` taglia `executionContinuation.messages` ma lascia `coverage` com'è. Nelle sessioni nuove `server-utils.js:1608` scrive «History is complete through the coverage cursor. Prefer source messages over summaries.» Il modello non sa che mancano dei messaggi, comprese istruzioni o vincoli di approvazione di Eros più vecchi degli ultimi 8. Agenti fuori prova: non toccati, perché il controllo `includes(agent.id)` con variabile vuota dà `[""]` e restituisce false.
- **Correzione** (dentro l'`if` della riga 2474):
  ```js
  const pkTolti = pkEc.messages.length - pkW.executionContinuation.messages.length;
  context.paperclipSessionHandoffMarkdown = [asString(context.paperclipSessionHandoffMarkdown, ""),
      `Nota: storico ridotto, ${pkTolti} messaggi più vecchi omessi. Leggi i commenti del ticket se ti serve il contesto precedente.`].filter(Boolean).join("\n");
  ```

### A12 — BASSO: le patch del 16/12 non sono registrate nel verificatore che parte all'avvio
- **Dove**: `.../paperclip-patch/patch/2026.1202.0/marcatori.json` non contiene marcatori `pk-nessuna-azione` né `pk-avvio-leggero`, e `08-filtro-risvegli.patch` (delle 19:11) non contiene `pkDecidiNessunaAzione` (`grep -c` = 0).
- **Effetto**: dopo una reinstallazione o un update npm, il `--ripara` del drop-in 50 rimette solo la versione vecchia. I drop-in 80 e 81 restano attivi senza il codice corrispondente, senza alcun avviso.
- **Correzione**: rigenerare `08-filtro-risvegli.patch` dal dist attuale, aggiungere `09-avvio-leggero.patch` e mettere in `marcatori.json` i marcatori `"// pk-nessuna-azione:inizio"` per queue.js, `"pkDecidiNessunaAzione"` per pk-filtro-risvegli.js e `"// pk-avvio-leggero:inizio"` per execute.js.

### A13 — BASSO: il log cresce senza limite
- **Dove**: `HB/pk-filtro-risvegli.js:105`: `appendFile` senza rotazione.
- **Prova**: 2,28 MB in circa 30 ore, quasi tutti in modo ombra. In modo `1` sono circa 45 righe all'ora (411 righe in 9,2 ore).
- **Correzione**: una regola logrotate (`~/.local/state/pk/filtro-risvegli.jsonl`, weekly, rotate 8, compress, copytruncate), oppure un controllo `stat().size > 50e6` che rinomina il file in `.1`.

---

## SOSPETTI (non verificati)

- **S1, avvio leggero**: `pkW.continuationSummary = null` quando la nota di handoff contiene «Issue continuation summary:». La nota però ne riporta solo i primi 1.500 caratteri (`server/dist/services/heartbeat/run-state.js:1078`, `slice(0, 1_500)`), quindi un riassunto più lungo perde la coda. Non ho verificato le lunghezze reali. Correzione: azzerare solo se `String(pkW.continuationSummary?.body ?? "").length <= 1500`.
- **S2**: la causa nel core del retry dopo la cancellazione (A1) non è identificata. Non ho trovato `pk_filtro*` nelle liste di `retries.js`. L'effetto invece è certo, perché `retry_of_run_id` punta al run scartato.
- **S3, carico**: il filtro gira **prima** del debounce (`queue.js:1969` contro `2068`), quindi i run tenuti in attesa fino a 10 minuti vengono rivalutati a ogni giro di claim con 2-8 query ciascuno. C'è un indice `issue_comments(issue_id)`. Non ho misurato l'impatto.
- **S4**: alle 19:55:00 nel journal c'è `TypeError: Cannot read properties of null (reading 'write')`, durante lo stop del servizio vecchio. Non sembra legato alle patch (non verificato).
- **Fuso orario**: nessun bug trovato. Il log scrive in UTC (`toISOString`), il DB usa timestamptz e i confronti passano da oggetti `Date`. Attenzione però nelle analisi: `psql` mostra gli orari in `+01`.
- **Riavvio**: la mappa per evitare doppioni si azzera a ogni riavvio, quindi c'è al massimo una riga ripetuta per i run ancora in coda. Non è un problema funzionale.

## Comandi principali usati (sola lettura)
- `diff <backup> <file>` per i 3 file e per il drop-in 80; `node --check` sui 3 file.
- `node --input-type=module -e "import * as m from './pk-filtro-risvegli.js'; ..."` per i casi di A2, A3 e A6.
- Query `pq.sh` su `heartbeat_runs` (`error_code='pk_filtro_nessuna_novita'`, `retry_of_run_id`), `agent_wakeup_requests` e `issue_comments`. Nessuna query su `activity_log` e nessuna scrittura.
