# A1 — Perché i run scartati dal pk-filtro ripartono subito con un retry

Data: 2026-12-16. Indagine in sola lettura su Paperclip 2026.1202.0.
`D` = `/home/mrxxx/.paperclip/cli/installs/npm/2026.1202.0/node_modules/@paperclipai/server/dist`.

## Verdetto

Il retry **non** parte dalla cancellazione in sé. Parte dai **tre meccanismi di recupero del lavoro assegnato**. Ognuno trova un ticket `todo`/`in_progress` il cui ultimo run è `cancelled` e non ha un percorso di esecuzione attivo, quindi lo considera "lavoro arenato" e lo fa ripartire.
Tutti e tre hanno la **stessa esenzione**: un run cancellato "da operatore", cioè `resultJson.cancelledByActorType` ∈ {`user`,`board`} oppure errorCode `operator_interrupted`. Il nostro filtro cancella con initiator `system` e senza `cancelledByActorType`, quindi l'esenzione non scatta mai.

| Reason del figlio | Casi | Ritardo (min / mediana / max) | Meccanismo | Punto |
|---|---|---|---|---|
| transient_failure_retry | 16 | 0,30 s / 1,56 s / 8 min 14 s | sweep dei ticket arenati (coda `stranded-assignments`) | recovery/service.js:3540 poi 1236-1258 |
| issue_recovery_action_restored | 8 | 1 min 30,3 s / 1 min 31,3 s / 8 min 57 s | invariante del lavoro assegnato (attesa di 90 s) e continuazione fresca | assigned-work-invariant.js:94,261 |
| issue_assignment_recovery | 2 | 0,21-0,25 s | coda del rilascio del ticket (recovery immediata) | wake-queue use-cases.js:451,466 |
| issue_continuation_needed | 1 | 0,03 s | come la riga sopra | idem |

Fonte: query sul DB (sezione "Prove").

## Catena causale

### 0. Il filtro cancella il run in coda
`services/heartbeat/queue.js:2064-2070` chiama `cancelRunInternal(id, "pk-filtro: nessuna novità", { errorCode: "pk_filtro_nessuna_novita" })`, senza `resultJson` e senza `suppressImmediateRecovery`, poi `setWakeupStatus(... "skipped")`.
- `services/heartbeat/run-control.js:891 cancelRun`: la cancellazione viene registrata da `requestedRunCancellation(options.resultJson ?? {}, reason)` (`services/run-cancellation.js:19-29`). Senza `cancelledByActorType` il risultato è `source:"control_plane"` con `initiator.type:"system"`, e non `"operator"`.
- `services/heartbeat/run-lifecycle.js:777-787`: un run legacy in coda e mai avviato riceve `executionRecovery:{kind:"bootstrap",providerWorkStarted:false}`. Lo si vede nel DB sul padre eaddf64b.
- `run-control.js:1312`: poi viene chiamato `releaseIssueExecutionAndPromote(cancelled, { suppressImmediateRecovery: options.suppressImmediateRecovery })`. Il valore è `undefined` perché il filtro non lo passa.

### A. Coda del rilascio (issue_assignment_recovery / issue_continuation_needed, 0,03-0,25 s, sincrona)
- `run-control.js:710-716` chiama `wakeQueue.releaseIssueExecution`.
- `modules/wake-queue/adapters/postgres.js:1228-1238` e `domain/policy.js:49-52`: se il run **non** è `issues.execution_run_id`, il rilascio si ferma ("released"). Commento a `postgres.js:1244`: «Enqueue does not stamp executionRunId until dispatch». Quindi questo ramo scatta solo nei pochi casi in cui il run scartato era già run di esecuzione (promosso).
- `application/use-cases.js:451`: `operatorStopped = cancelled && run.operatorStopped`. `adapters/postgres.js:102-117 isOperatorStoppedRunRow` è vero solo con `cancellation.source==="operator"`, errorCode in `OPERATOR_STOP_ERROR_CODES` o `cancelledByActorType` user/board. Per noi è **falso**.
- `use-cases.js:466` `immediateApplies` (ticket todo/in_progress, run cancelled) e `policy.js:186-208` portano a `queue_recovery`. Poi `use-cases.js:606-648` e `postgres.js:634-683 queueImmediateRecoveryRun` creano un run con `retryOfRunId = run cancellato`. La wake reason viene da `policy.js:100-111`: todo dà `issue_assignment_recovery`, altrimenti `issue_continuation_needed`.
- Prova: i figli hanno `context_snapshot.source` = `issue.assignment_recovery` / `issue.continuation_recovery` e `retryReason` = `assignment_recovery` / `issue_continuation_needed`, cioè proprio le etichette di `policy.js:100-111`.

### B. Sweep dei ticket arenati (transient_failure_retry, 0,3-1,8 s, asincrona)
- La scrittura terminale e la cancellazione notificano le code di recupero del ticket (`services/issue-recovery-notifications.js:13-21`, coda `stranded-assignments` registrata in `services/recovery/work.js:417` sugli stati todo/in_progress/in_review). Il worker parte entro circa 1 s: da qui il ritardo di 0,3-1,8 s. I casi da minuti sono il backstop periodico (`ISSUE_RECOVERY_BACKSTOP_MS` = 5 min, `issue-recovery-notifications.js:4`).
- `services/recovery/service.js:3265 reconcileStrandedAssignedIssues`: i candidati sono solo i ticket `todo`/`in_progress`/`in_review` (riga 3269). Con `latestRun` = il nostro run cancellato si passa per `hasActiveExecutionPath` (3494): nessun run attivo, quindi si prosegue.
- `service.js:3540-3543`: `if (isOperatorCancelledRun(executionRecoverySource, agentId)) { operatorCancelExempted++; continue; }`. `isOperatorCancelledRun` (`service.js:558-572`) è vero solo con `operator_interrupted` o `resultJson.cancelledByActorType` ∈ {user, board}. Il campo è letto tramite `recovery/run-result-read.js:3-7`, che lo include. Per noi è **falso**, quindi niente esenzione.
- Si arriva a `enqueueStrandedIssueRecovery({retryOfRunId: latestRun.id})`: per todo `service.js:4028`, per in_progress `service.js:4303`.
- `service.js:1236-1258`: se il predecessore è `cancelled` e legacy, viene chiamato `deps.scheduleRecoveryRetry(predecessor.id)`.
- `services/heartbeat.js:460-479` chiama `scheduleBoundedRetryForRun(run, agent)` senza opzioni.
- `services/heartbeat/retries.js:332-335`: senza opzioni si usa il lane di default `retryReason = transient_failure` e `wakeReason = "transient_failure_retry"` (riga 44). Il ritardo base è 30 s (primo tentativo) con jitter; il budget è 2 tentativi.
- Prova: evento del padre eaddf64b seq 2, `"Scheduled bounded retry 1/2"`, payload `{"retryReason":"transient_failure","baseDelayMs":30000,"delayMs":24235,"retryRunId":"7f670261-..."}`. Il figlio ha `scheduled_retry_reason=transient_failure` e la stessa `context_snapshot` del padre (source `issue.comment`) più `retryOfRunId`.

### C. Invariante del lavoro assegnato (issue_recovery_action_restored, circa 90 s)
- `services/recovery/assigned-work-invariant.js:129-132`: in esame ci sono i ticket todo/in_progress/blocked. `settlingUntil` (215-237) dà `finishedAt + SETTLING_GRACE_MS` (90 s, riga 94). Passati i 90 s senza un percorso pendente scatta la violazione `no_pending_path`.
- `waitingReason` (250-261): `openBlockers>0` dà "dependency" (nessuna azione). `latestRun.operatorStopped` dà "user_stop" (nessuna azione). `operatorStopped` è calcolato in `assigned-work-sweep.js:345-346` con la stessa regola (`operator_interrupted` o `cancelledByActorType` user/board), quindi per noi è **falso**.
- `recovery/sweep-saved-work-continuation.js:9,19-22` chiama `continueFreshInTransaction(trigger "assigned_work")` sul run cancellato. Questo produce un'azione di recupero `executionReconciliation`. Poi `services/execution-recovery-resolution.js:425-441` sveglia con `reason "issue_recovery_action_restored"` e `retryOfRunId = decision.runId`.
- Prova: issue_recovery_actions 117a6441 ha `evidence.freshContinuation.trigger="assigned_work"`, `failureCode="pk_filtro_nessuna_novita"`, `sourceRunId=029f4e8f`, `continuationRunId=800929b5`. Il padre è finito alle 21:14:25.479, `recordedAt` è 21:15:55.528, cioè +90,05 s = SETTLING_GRACE_MS.

## Perché issue_blocker_stalled non genera mai retry

Il filtro scarta `issue_blocker_stalled` quasi solo con il motivo «attesa tipizzata: blocked con N bloccanti aperti» (`heartbeat/pk-filtro-risvegli.js:149-151`): 272 casi su 282, senza retry. Il ticket è quindi `blocked`:
- A: `immediateApplies` richiede todo/in_progress (`use-cases.js:466`), quindi "released";
- B: i candidati sono solo todo/in_progress/in_review (`service.js:3269`);
- C: `blocked` è in esame, ma `openBlockers>0` dà "dependency" (`assigned-work-invariant.js:250`), quindi nessuna azione.

Lo stesso vale per tutti gli scarti con ticket `done`/`cancelled`/`blocked`. Gli scarti `issue_disposition_repair` e `issue_commented` invece avvengono con il ticket `in_progress`/`todo`, motivo «nessuna azione» o «commento solo informativo», e quindi entrano nei rami A/B/C.

Incrocio motivo del filtro (`~/.local/state/pk/filtro-risvegli.jsonl`) e retry, nel formato (reason, motivo, ha retry):
```
272 ('issue_blocker_stalled', 'blocked', False)
 10 ('issue_blocker_stalled', "nessuna novità dall'ultimo run concluso", False)
 14 ('issue_disposition_repair', 'ultimo run: nessuna azione, ...', True)
  2 ('issue_disposition_repair', 'ultimo run: nessuna azione, ...', False)
  1 ('issue_disposition_repair', 'blocked', False)
  8 ('issue_commented', 'commento di bot/sistema solo informativo', True)
  2 ('issue_commented', 'commento solo informativo', True)
  1 ('issue_execution_promoted', 'ultimo run: nessuna azione, ...', True)
  1 ('issue_continuation_needed', "nessuna novità ...", True)
  1 ('issue_children_completed', 'ticket chiuso (done)', True)
```
Le eccezioni senza retry, controllate una per una con activity_log:
- 3 casi su KRE-24362 (f8cb8ad9, ccbb51d1, 3f2770e1): ticket `blocked` al momento dello scarto (`issue.disposition_repair_escalated` / `issue.updated status blocked` prima del `finished_at`).
- 4848a29b: non era l'ultimo run del ticket. Lo scarto d4277ebe sullo stesso ticket, 11 s dopo, ha preso il retry (589b3390). Lo sweep legge solo il run più recente: un retry per ticket.

Nessun run scartato con retry aveva un altro run attivo sullo stesso ticket al momento della fine (query `altri_attivi` = 0 per tutti i 27).

## Costo osservato
Figli nati da scarti: 22 `succeeded`, 4 `cancelled`. `usage_json.inputTokens` dei figli: transient 618.029, action_restored 339.425, assignment 25.282 (la cache scritta è inclusa, vedi `reference_paperclip_db_token_metriche`). Ci sono 5 catene retry-di-retry (nipoti di uno scarto). Esempio: 589b3390 cancellato con `issue_dependencies_blocked`, poi e18f3c7d `succeeded`.

## Proposta (non applicata)

**Proposta principale, un solo campo che spegne A, B e C.** Nel blocco pk-filtro di `queue.js:2068`:
```js
await cancelRunInternal(pkRun.id, "pk-filtro: nessuna novità", {
  errorCode: "pk_filtro_nessuna_novita",
  resultJson: { cancelledByActorType: "board" },   // = stop deliberato: niente recupero automatico
  suppressImmediateRecovery: true,                  // ridondante per A, esplicito
});
```
- A: `isOperatorStoppedRunRow` diventa vero (`postgres.js:116-117`, e `cancellation.source` diventa "operator" via `run-cancellation.js:22-25`), più `suppressImmediateRecovery` (`run-control.js:1312` → `use-cases.js:452`).
- B: `isOperatorCancelledRun` diventa vero (`service.js:570-571`), quindi `operatorCancelExempted`.
- C: `operatorStopped` diventa vero (`assigned-work-sweep.js:346`), quindi "user_stop".
- L'esenzione vale solo finché il run scartato resta l'ultimo del ticket: un evento vero successivo crea un run nuovo e la scavalca (commento a `service.js:550-556`).
- Perché "board" e non "user": `supersedesCaseHandoff` (`run-control.js:902`) scatta solo con "user" e cancellerebbe i case handoff del ticket.
- Effetti collaterali da accettare: nell'interfaccia lo stop risulta "da operatore" (`initiator.type:"user"`, source "operator"). Il report dell'invariante classifica il ticket come "user_stop" invece di violazione. L'errorCode `pk_filtro_nessuna_novita` resta invariato, quindi le query `like 'pk_filtro%'` continuano a funzionare.
- Da verificare dopo l'applicazione: `heartbeat_runs.result_json->>'cancelledByActorType'='board'` sugli scarti nuovi, e zero figli con `retry_of_run_id` su scarti successivi al deploy.

**Alternative scartate:**
- Usare errorCode `operator_interrupted`: funziona per B e C, ma si perde l'etichetta `pk_filtro_*` e si falsano le metriche.
- Aggiungere il codice a `NON_RETRYABLE_CONTINUATION_ERROR_CODES`: lo sweep porterebbe il ticket in `blocked` (`service.js:4247-4262`), peggio.
- Solo `suppressImmediateRecovery`: copre A (3 casi su 27), non B (16) né C (8).
- `setWakeupStatus` prima della cancellazione: non cambia niente, nessuno dei tre rami legge lo stato della wake.
- Scartare la wake prima che diventi run: eviterebbe anche il run cancellato, ma richiede una patch in `enqueueWakeup` (più invasiva), e oggi il filtro decide al momento del claim usando i dati del run.

## Prove (query letterali usate)
```
-- coppie e reason
select p.id, h.id, w.reason, h.scheduled_retry_reason, h.created_at-p.finished_at ... where p.error_code like 'pk_filtro%'
-- eventi padre eaddf64b
1|info|run cancelled    payload cancellation source control_plane, initiator system, expected true
2|warn|Scheduled bounded retry 1/2 for 2026-12-16T12:37:19.015Z   {"delayMs":24235,"retryRunId":"7f670261-...","baseDelayMs":30000,"retryReason":"transient_failure","scheduledRetryAttempt":1}
-- result_json padre eaddf64b (legacy, mai avviato)
{"stopReason":"cancelled","cancellation":{...,"source":"control_plane","initiator":{"type":"system"}},"executionRecovery":{"kind":"bootstrap","providerWorkStarted":false},"startupCancellation":{"errorCode":"pk_filtro_nessuna_novita",...}}
-- firma temporale per reason del figlio
issue_assignment_recovery|2|0.213s|0.213s|0.251s|issue.assignment_recovery|assignment_recovery
issue_continuation_needed|1|0.033s|...|issue.continuation_recovery|issue_continuation_needed
issue_recovery_action_restored|8|1:30.33|1:31.27|8:56.70|execution.reconciled|-
transient_failure_retry|16|0.303s|1.555s|8:14.74|issue.comment,issue.deliberate_wait_disposition_repair|transient_failure
```

## Resta aperto
- Le occorrenze da minuti dei rami B e C (transient 2:54-8:14, action_restored 3:47-8:57) sono attribuite al backstop periodico (5 min) e ai ricontrolli dell'invariante. Il trigger esatto di ogni singolo caso non è ricostruibile: Paperclip non registra quale passata dello sweep ha creato il retry (nessuna riga in activity_log per `scheduleRecoveryRetry`). Il meccanismo e il punto di codice sono gli stessi.
