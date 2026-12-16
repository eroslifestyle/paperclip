# Analisi run Paperclip falliti (16/12/2026)

Sola lettura su Postgres Paperclip (`heartbeat_runs`, `agent_wakeup_requests`, `agents`). Nessuna modifica a DB, codice o servizi.
Date: il giorno è `coalesce(finished_at, created_at)` in ora di Roma. Ogni cifra è una query eseguita (vedi in fondo).

## 1. Correzioni al brief

| Dato dichiarato | Misurato |
|---|---|
| 3.518 falliti | 3.848 totali (status `failed` 3.831 + `timed_out` 17, da inizio storico). Con error_code dal 04/11: 3.535 |
| picco 13/11 con 1.363 | 1.370 falliti su 1.918 run |
| Boss 1.691 | Boss 1.855 (storico); dal 04/11 non isolato |
| codici | confermati: acpx_turn_failed 2.044, adapter_failed 567, provider_quota 414, process_lost 363 (dal 04/11) |

## 2. Falliti per giorno (dal 04/11)

| Giorno | Falliti | Totali |
|---|---|---|
| 13/11 | 1.370 | 1.918 |
| 10/12 | 324 | 1.579 |
| 09/11 | 276 | 1.147 |
| 13/12 | 93 | 2.605 |
| 12/12 | 97 | 1.816 |
| 09/12 | 210 | 1.105 |
| 02/12 | 192 | 1.786 |
| 16/12 (fino alle 19:46) | 79 | 2.219 |

Ultimi 7 giorni (da 09/12): ~700 falliti codificati. Dal 15:18 del 16/12: 0 falliti su 421 run.

## 3. Falliti per codice (dal 04/11) e per agente (ultimi 7 giorni)

| Codice | Dal 04/11 | Ultimi 7 gg | Agenti principali (7 gg) |
|---|---|---|---|
| acpx_turn_failed | 2.044 | 87 | VideoEditor 25, Luna 12, Medico 9 |
| adapter_failed | 567 | 373 | ContentCreatorGemini 343, Qwen 13 |
| provider_quota | 414 | 66 | AutomationEngineer 25, Boss 20, Sabrina 11 |
| process_lost | 363 | 77 | VideoEditor 15, AutomationEngineer 11, WebDeveloper 10 |
| provider_session_open_rejected | 46 | 46 | Lia · Bodycharme 46 |
| setup_failed | 39 | 13 | Boss 11 |
| claude_cli_version_incompatible | 38 | 38 | Boss 38 |
| timeout | 17 | — | — |

Totale per agente (storico): Boss 1.855 · ContentCreatorGemini 532 · ArchivioManager 239 · ArtDirector 209 · WebDeveloper 197.

## 4. Messaggi d'errore più frequenti (normalizzati, dal 04/11)

**acpx_turn_failed (2.044)**
1. «API Error … Anthropic OAuth subscription token mancante o scaduto. Esegui `claude login`» — 1.449. Token OAuth mancante o scaduto. Causa dominante.
2. «Cannot connect to host api.anthropic.com … Name or service not known» — 380. Rete/DNS verso l'API.
3. «ACP agent disconnected during request (connection_close)» — 59.
4. «Can't reach the API server … (ENOTFOUND)» — 50. DNS.
5. «You're out of usage credits» — 38. Crediti esauriti.

**adapter_failed (567)**
1. «Individual quota reached … Resets in …» — 533. Limite dell'account, con reset noto.
2. «Adapter failed» — 8.

**provider_quota (414)**
1. «You've hit your weekly limit · resets … (Europe/Rome)» — circa 404 nei messaggi varianti. Limite settimanale.

**process_lost (363)**
1. «child pid N is no longer running; retrying once» — 196.
2. «server may have restarted» — 141 + 26. Coincide con i riavvii dei servizi (non verificato sulla correlazione temporale).

**provider_session_open_rejected (46)**
1. «PRP command session.open failed … command_execution_failed». Tutti su Lia · Bodycharme. Causa non verificata.

**claude_cli_version_incompatible (38)**
1. «claude-fable-N requires Claude Code N or newer … Set CLAUDE_CODE_EXECUTABLE in the agent env». Tutti Boss.

**Altri**
- «API Error … cache_control.ttl» — 29. Errore di formato messaggi nell'adapter.
- «Overloaded» — 8, «Connection refused (ECONNREFUSED)» — 13.
- setup_failed «ENOSPC: no space left on device» — 7; «write … Unknown system error» — 16.
- timeout: «Run exceeded the adapter execution timeout» — 17.

## 5. Ritentativi (`transient_failure_retry`)

- Run con wakeup `transient_failure_retry` (storico): 2.564.
- Dal 04/11: 2.343 run collegati. Esito: failed 1.467 (63%), succeeded 499, cancelled 361, interrupted 15, timed_out 1.
- Quindi quasi due ritentativi su tre finiscono di nuovo in fallimento. Un retry su errore di token scaduto o su quota è certamente inutile (non verificato per ogni caso, ma dal messaggio è deterministico).

## 6. Token consumati dai falliti (inizio run vs token)

- Run falliti senza `started_at`: 0 su tutti i codici.
- Run falliti con input+output = 0 token:

| Codice | Run | Senza token | Durata media (s) |
|---|---|---|---|
| acpx_turn_failed | 2.044 | 2.034 | 334 |
| adapter_failed | 567 | 552 | 20 |
| provider_quota | 414 | 407 | 47 |
| process_lost | 363 | 353 | 696 |
| provider_session_open_rejected | 46 | 46 | 108 |
| setup_failed | 39 | 39 | 6 |
| claude_cli_version_incompatible | 38 | 38 | 4 |
| timeout | 17 | 10 | 7.842 |

Conclusione: quasi tutti i falliti non consumano token. Il costo è in run, in code e in ritentativi, non in token.

## 7. Costo stimato dei token dei falliti (listino $/M, dal 04/11)

Formula del brief: inputTokens × cache_write + cachedInputTokens × cache_read + outputTokens × output. Nota: qui `cachedInputTokens` è letto come cache_read. La formula applica cache_write all'input, come da brief (non verificato se è la scelta corretta).

| Modello | Run | Input (M) | Cache read (M) | Output (M) | $ stimati |
|---|---|---|---|---|---|
| sonnet | 2.128 | 4,51 | 56,53 | 0,341 | ~39 |
| opus | 224 | 0,43 | 41,40 | 0,227 | ~87 |
| haiku | 258 | 0,30 | 1,47 | 0,018 | ~0,6 |
| fable | 80 | 0 | 0 | 0 | 0 |
| altri (gemini, qwen, ecc.) | 845 | — | — | — | non prezzati |

Totale stimato: ~127 $ sui modelli con listino. Opus pesa per la cache read (~62 $).

## 8. Tendenza dopo il riavvio delle 15:17 del 16/12

- Dal 15:18 ad adesso (~19:47): 0 falliti su 421 run.
- Stessa fascia di ieri (15/12, 15:18–19:47): 0 falliti su 185 run.
- Quindi il confronto non mostra un calo: ieri nella stessa fascia era già a zero. Il 16/12 prima delle 15:18 aveva 79 falliti.
- Conclusione: il dato dopo il riavvio è buono ma breve (4 ore) e con poco traffico. Non verificato che sia dovuto al fix.

## 9. Cause e rimedi proposti

Ogni voce: causa, dove si interviene, stima risparmio. «Non verificato» = ipotesi.

**C1. Token OAuth scaduto/mancante (1.449 run, acpx_turn_failed).** Il dato più grosso.
- Rimedio: rinnovare `claude login` per gli account degli agenti colpiti; verificare il symlink `~/.claude/.credentials.json` per gli agenti Paperclip (memoria: agenti su account kinesiologiapetrelli). Alert quando compare questo messaggio.
- Dove: account/credenziali (fuori dal codice). Istruzioni di login: Eros.
- Risparmio: ~1.449 run di codice e di ritentativi, ~0 $ di token. Non verificato quali agenti.

**C2. Rete/DNS verso api.anthropic.com (~450 run).** ENOTFOUND, «Name or service not known», ECONNREFUSED.
- Rimedio: backoff con retry, e stop dei ritentativi quando il DNS è giù. Verificare da leobox la risoluzione DNS nei momenti dei picchi (non verificato).
- Dove: adapter/patch Paperclip (backoff) + controllo rete.
- Risparmio: ~450 run; i ritentativi inutili cadono quasi tutti.

**C3. Limiti account: quota individuale e settimanale (533 + ~404 run).**
- Rimedio: non riprogrammare un agente finché non passa il «Resets in/resets at» indicato. Oggi i ritentativi lo ignorano.
- Dove: patch Paperclip (scheduler/backoff) o cambio di account/modello per gli agenti più esposti.
- Risparmio: ~900 run. $ ≈ 0 (sono fallimenti senza token), ma tolgono code e rumore.

**C4. process_lost (363 run, ~700 s medi).** Messaggio «server may have restarted» (167 run) coincide con i riavvii dei servizi.
- Rimedio: non riavviare servizi con run attivi, oppure marcare i run come interrotti invece di ritentarli subito. Non verificato sulla correlazione temporale.
- Dove: procedura di deploy (guardiano) + patch Paperclip.
- Risparmio: fino a ~167 run se i riavvii sono la causa.

**C5. Claude Code CLI troppo vecchio per Fable (38 run, Boss).** Rimedio già noto: impostare `CLAUDE_CODE_EXECUTABLE` in `adapterConfig.env` dell'agente (memoria: env agenti, non settings). Dove: configurazione agente Boss. Risparmio: 38 run, cessa del tutto.

**C6. provider_session_open_rejected (46 run, Lia · Bodycharme).** Causa non verificata: il comando PRP session.open è rifiutato. Dove: adapter PRP. Risparmio: 46 run.

**C7. Errore cache_control.ttl (29 run).** Formato messaggi nell'adapter, non verificato dove. Dove: adapter. Risparmio: 29 run.

**C8. Ritentativi che falliscono di nuovo (1.467 su 2.343).** Rimedio trasversale: nessun ritentativo automatico per errori deterministici (auth, quota, version, DNS persistente), tetto di 1 ritentativo per run. Dove: patch Paperclip sul `transient_failure_retry`. Risparmio: stimabile solo con l'elenco dei codici nei ritentativi; non verificato, ordine di grandezza fino a ~1.000 run.

## 10. Non misurato

- Correlazione precisa dei process_lost con i riavvii (richiede gli orari dei riavvii dei servizi).
- Quali agenti hanno il token OAuth scaduto (richiede la lista account per agente).
- Errori ENOSPC: spazio disco al momento dei fallimenti, non controllato.
- Il confronto orario 15:18 è basato su sole 4 ore dopo il riavvio.

## 11. Query usate

```sql
-- status
select status, count(*) from heartbeat_runs group by 1 order by 2 desc;
-- codici
select coalesce(error_code,'(null)'), count(*) from heartbeat_runs
 where status in ('failed','timed_out') and created_at>='2026-11-04' group by 1 order by 2 desc;
-- per giorno
select date_trunc('day', coalesce(finished_at, created_at))::date d,
       count(*) filter (where status in ('failed','timed_out')) f, count(*) total
  from heartbeat_runs where created_at>='2026-11-04' group by 1 order by 1 desc;
-- agente x codice (7 gg)
select a.name, coalesce(r.error_code,'(null)'), count(*) from heartbeat_runs r
  join agents a on a.id=r.agent_id
 where r.status in ('failed','timed_out') and r.created_at>=now()-interval '7 days' group by 1,2 order by 3 desc;
-- messaggi normalizzati
select coalesce(error_code,'(null)'),
       left(regexp_replace(regexp_replace(coalesce(error,''),'[0-9a-f]{8}-[0-9a-f-]{27,}','<id>','g'),'[0-9]+','N','g'),160), count(*)
  from heartbeat_runs where status in ('failed','timed_out') and created_at>='2026-11-04' group by 1,2 order by 3 desc limit 25;
-- retry
select r.status, count(*) from heartbeat_runs r
  join agent_wakeup_requests w on w.id=r.wakeup_request_id
 where w.reason='transient_failure_retry' and r.created_at>='2026-11-04' group by 1;
-- token vs avvio
select coalesce(error_code,'(null)'), count(*),
       count(*) filter (where started_at is null),
       count(*) filter (where coalesce((usage_json->>'inputTokens')::bigint,0)+coalesce((usage_json->>'outputTokens')::bigint,0)=0),
       round(avg(extract(epoch from (finished_at-started_at)))) from heartbeat_runs
 where status in ('failed','timed_out') and created_at>='2026-11-04' group by 1 order by 2 desc;
-- costo per famiglia modello (usage_json.model, inputTokens, cachedInputTokens, outputTokens)
select case when usage_json->>'model' ilike '%opus%' then 'opus' when ... end m, count(*), sum(...)
  from heartbeat_runs where status in ('failed','timed_out') and created_at>='2026-11-04' group by 1;
-- confronto orario
select count(*) filter (where status in ('failed','timed_out')), count(*)
  from heartbeat_runs where created_at>='2026-12-16 15:18+01';
select count(*) filter (where status in ('failed','timed_out')), count(*)
  from heartbeat_runs where created_at>='2026-12-15 15:18+01' and created_at<'2026-12-15 19:47+01';
```
