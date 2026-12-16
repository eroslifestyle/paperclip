# G — Perché i run di Greta hanno contesti così grandi (audit 16/12/2026, sola lettura)

Agente Greta `f767dd4d-…` (claude-haiku-5-5). Finestra: 7 giorni fino al 16/12 22:14.
Strumenti: `script/pq.sh` (DB), transcript in `config-claude/projects/*/<persistedSessionId>.jsonl`
(conteggio per `message.id` distinto, solo messaggi con timestamp dentro started_at/finished_at del run).
Script di misura (scratch, fuori progetto): `/tmp/greta-audit/runs.py`, `sect.py`; output `greta7d.tsv`, `sabrina7d.tsv`.

## Verdetto

Il 95,6% della spesa di Greta in 7 giorni viene da **un solo ticket in loop**, KRE-22720, già fermato il 14/12 alle 09:07.
Il contesto enorme non è una caratteristica normale di Greta. Il ticket ha accumulato 571 messaggi e Paperclip
li rimetteva **tutti** nel primo prompt di ogni run (`coverage.kind = full_task_history`).
Fuori da quel ticket Greta costa 0,016 $/run, con un prompt di partenza di circa 41-55K token e nessuna richiesta sopra 100K dal 15/12.

## 1. Numeri di base (DB)

| Misura | Valore | Prova |
|---|---|---|
| Run 7 gg | 922 (845 con costUsd), 147,34 $ | `heartbeat_runs` agent_id Greta, created_at > now()-7d |
| Per giorno | 13/12: 591 run, 85,48 $ · 14/12: 138 run, 58,99 $ · altri 6 giorni insieme: 2,99 $ | group by giorno |
| KRE-22720 | **461 run, 140,84 $ (95,6%)**, dal 13/12 04:46 al 14/12 09:00 | group by issue |
| Tutto il resto | 461 run, 6,50 $ | differenza |
| Richieste > 100K (transcript, 781 run) | 933, di cui **922 su KRE-22720**; dal 15/12: **0** su 784 richieste | `greta7d.tsv` |
| Primo prompt medio | KRE-22720 259K · altri ticket 51K · dal 15/12 41K | `greta7d.tsv` |
| Run dopo il 16/12 19:55 | **0**: ultimo run 19:54:41 (cancelled); 0 `agent_wakeup_requests` dopo le 19:55 | query `max(created_at)` e wake dopo 19:55 |

Il campione «5 dopo 19:55» **non si può misurare adesso**: Greta non è stata più svegliata.
L'effetto dell'avvio leggero su Greta si vedrà solo al prossimo risveglio.

## 2. Campione di 10 run (5 dal loop, 5 normali del 16/12; orari UTC)

Prompt = input + cache_read + cache_creation di una richiesta.

| run | inizio | ticket / motivo | costo $ | richieste | >100K | prompt 1ª | prompt ultima |
|---|---|---|---|---|---|---|---|
| 4316ad08 | 13/12 07:31 | KRE-22720 blockers_resolved | 0,084 | 2 | 2 | 110.735 | 112.026 |
| 72cc2fd0 | 13/12 12:32 | KRE-22720 disposition_repair | 0,292 | 3 | 3 | 224.406 | 226.995 |
| ec995632 | 13/12 18:33 | KRE-22720 blockers_resolved | 0,425 | 3 | 3 | 326.309 | 327.725 |
| fcf2758c | 14/12 01:31 | KRE-22720 disposition_repair | 0,531 | 2 | 2 | 420.157 | 421.300 |
| 15089a21 | 14/12 07:54 | KRE-22720 disposition_repair | 0,666 | 4 | 4 | 484.541 | 487.268 |
| a9e26c6d | 16/12 16:32 | KRE-24627 commented | 0,011 | 2 | 0 | 44.094 | 44.720 |
| 74608b30 | 16/12 16:34 | KRE-24003 commented | 0,005 | 1 | 0 | 41.316 | 41.316 |
| fbe73e9d | 16/12 16:44 | KRE-24325 monitor_due | 0,018 | 3 | 0 | 44.855 | 68.521 |
| dd03343f | 16/12 16:52 | KRE-24325 disposition_repair | 0,014 | 3 | 0 | 45.131 | 48.064 |
| b216d53f | 16/12 18:06 | KRE-8612 monitor_due | 0,021 | 3 | 0 | 54.913 | 77.385 |

Nel loop il peso è **tutto nel prompt di partenza**: la differenza tra la prima e l'ultima richiesta è di 1-3K token.
Il primo prompt su KRE-22720 cresce in modo lineare con i commenti: 28.533 token al primo run (03:47 UTC del 13/12),
110K alle 07:31, 224K alle 12:32, 485K alle 07:54 del 14/12.

## 3. Scomposizione del prompt di partenza

Dimensioni in caratteri misurate nel transcript (`api-request-shape`, `api-request-blob`, sezioni del primo messaggio user).
I token sono stimati con il rapporto caratteri/token misurato sulla stessa richiesta: 2,25 per fbe73e9d e 2,09 per 15089a21.

| Componente | fbe73e9d (normale) | 15089a21 (loop) |
|---|---|---|
| System prompt Claude Code + **AGENTS.md** (2.400 B, in coda al system) | 12.699 c ≈ 5,6K | 12.699 c ≈ 6,1K |
| Definizioni tool (10: Agent, Bash, Edit, ListAgents, Read, ScheduleWakeup, Skill, ToolSearch, …, Write) | 23.648 c ≈ 10,5K | 23.654 c ≈ 11,3K |
| `~/.paperclip/CLAUDE.md` (system-reminder) | 20.505 c ≈ 9,1K | 19.196 c ≈ 9,2K |
| Memoria auto, email, attribution | 1.888 c ≈ 0,8K | 1.233 c ≈ 0,6K |
| Elenco skill (5: codici-verifica, complain, paperclip, para-memory-files, suggestion-box) | 4.027 c ≈ 1,8K | 4.027 c ≈ 1,9K |
| «Fresh session handoff» | 7.471 c ≈ 3,3K | 19.575 c ≈ 9,3K |
| Wake payload | 483 c ≈ 0,2K | 1.693 c ≈ 0,8K |
| **Storico commenti** («Current request and continuation context») | 14.995 c ≈ 6,7K | **893.375 c ≈ 426K (88%)** |
| «Untrusted continuation evidence» (riassunto + recoveryOutcomes) | 8.929 c ≈ 4,0K | 32.932 c ≈ 15,7K |
| Contesto ticket, descrizione, note runtime/API/connessioni | 6.367 c ≈ 2,8K | 6.601 c ≈ 3,2K |
| **Totale misurato** | 101.012 c = **44.855 tok** | 1.014.985 c = **484.541 tok** |

- **Parte fissa** (system, tool, CLAUDE.md, skill e note), uguale in ogni run: circa 31K token.
  CLAUDE.md oggi è 10.201 B (mtime 16/12 21:58), dopo i run misurati: circa 4,5K token in meno per richiesta da ora.
- **AGENTS.md** pesa solo 2.400 B, circa 1,1K token. La sua prima riga però ordina di «leggere per intero nucleo.md a ogni run».
  nucleo.md è di 41.420 B. Dal 15/12 nucleo.md compare in 74 run su 116 (29 Read complete), in media 10.310 caratteri per run,
  circa 4,6K token, che restano anche nelle richieste successive dello stesso run.
- **Storico nel loop**: 571 messaggi (444 di Greta, 127 di sistema «Paperclip exhausted the bounded … disposition repair»),
  in media 1.270 caratteri ciascuno. Gli ultimi 8 messaggi valgono 9.546 caratteri.
- **Sessione ripresa**: non conta. Greta ha `sessionReused=true` solo in 11 run su 845 (0,05 $).
  Ogni run del loop era `freshSession=true` e ricaricava tutto da zero come cache_creation: 471.667 token di cache scritta nella prima richiesta di 15089a21.
- **Allegati e file letti**: in media 6.736 caratteri per run di output Bash e 10.310 di nucleo.md (dal 15/12).
  Nessun allegato grande nel primo prompt.

## 4. Il ticket «senza prefisso»

| Gruppo (7 gg, run con costo) | run | $ | ticket |
|---|---|---|---|
| KRE-22720 «Gaia · invito alla video-intervista …» | 441 | 140,84 | 1 |
| Titoli «Telegram · GaiaSuite · …» | 113 | 1,70 | 29 |
| Altri senza prefisso | 42 | 0,71 | 15 |
| Con prefisso (RICHIESTA:, ATTESA:, …) | 249 | 4,10 | 21 |

Senza prefisso in totale: 596 run, 143,25 $. Il brief parlava di 574 run e 143 $, che rientra in questo totale.
Il 98% di quel costo è KRE-22720.

- KRE-22720: creato il 13/12, oggi `cancelled`. Descrizione di 974 caratteri, **577 commenti**: 442 di Greta, in totale 674.513 caratteri;
  128 di sistema; 5 di Boss; 1 di AutomationEngineer; 1 della board.
- **Non è un ticket permanente del topic**. I messaggi Telegram di Gaia aprono un ticket nuovo ciascuno (29 ticket «Telegram · …», 1,70 $ in tutto).
  KRE-22720 era un normale compito di Boss che è entrato in loop.
- **Perché il loop**. Greta non riusciva a chiudere il ticket con una disposizione valida. Il ticket era `in_progress` in attesa della risposta di Gaia.
  Il monitor restituiva 404, la creazione del BLOCCO a Boss falliva con «non trovato»/`delegation_cycle`, e `blocked` veniva rifiutato senza un bloccante
  (commenti di Greta 13/12 03:48, 14/12 07:53).
  Paperclip la risvegliava **1-2 secondi dopo la fine di ogni run** (mediana: 1,0 s per disposition_repair, 2,0 s per blockers_resolved).
  Motivi dei 461 run: disposition_repair 294, blockers_resolved 126, execution_promoted 20, continuation_needed 16.
  Boss alle 07:05 del 14/12: «questo ticket genera circa 85 run al giorno di riparazione».
  La board l'ha fermato alle 09:07 del 14/12: «Fermato il ciclo di sveglie (440 run in un giorno, ~161 M token…)», sostituito da KRE-23549.

## 5. Run «nessuna azione»

Il criterio è il primo commento del run che corrisponde alla regex `^(nessuna azione|niente da fare|nulla da fare|nessuna novit)`, come nel filtro.

| | run | $ | primo prompt medio | richieste > 100K |
|---|---|---|---|---|
| Tutti (DB) | 236 | 59,24 | — | — |
| KRE-22720 | 158 | 57,91 | 293K | 345 |
| Altri ticket | 74 | 1,31 | 69K | 10 |

- **Perché partono**. Su KRE-22720: blockers_resolved 77 run (25,08 $), disposition_repair 61 (23,82 $),
  continuation_needed 13 (5,75 $), execution_promoted 7 (3,25 $). Sugli altri ticket soprattutto KRE-15068
  (disposition_repair 22, blockers_resolved 24). Il primo commento di sistema lo dice in chiaro:
  «Il risveglio "blocchi risolti" non corrisponde allo stato reale» (Greta, 13/12 14:23).
- **Quanto caricano**. Nel loop 293K token di primo prompt per scrivere «nessuna azione». Fuori dal loop 69K.
- Fuori dal loop i run «nessuna azione» sono un costo marginale: 1,31 $ in 7 giorni.

## 6. Confronto con Sabrina

| | Greta | Sabrina |
|---|---|---|
| Modello, compaction | haiku-5-5, maxRawInputTokens 300000, maxSessionRuns 8 | identici (`agents.runtime_config`) |
| Run 7 gg (con costo) / $ | 845 / 147,34 | 1.407 / 38,56 |
| Ticket in loop | KRE-22720: 461 run, 140,84 $, 577 commenti, costo massimo 0,719 $/run | **KRE-21611**: 213 run, 17,76 $ (46% del suo costo), 272 commenti, costo massimo 0,281 $/run |
| Motivi del loop | disposition_repair 294 + blockers_resolved 126 | disposition_repair 129 + blockers_resolved 60 |
| Risveglio dopo la fine del run | 1-2 s | 1,4-1,7 s (stesso meccanismo) |
| Durata del loop | 28 h continue (3,7 min/run) | dall'11/12 al 16/12, a raffiche (35,7 min/run in media) |
| Fuori dal loop | 6,50 $ / 461 run = 0,014 $/run | 20,80 $ / circa 1.194 run = 0,017 $/run |
| Primo prompt medio da transcript | 51K (fuori loop) | 57,5K |

Sabrina non ha un contesto diverso. Ha avuto lo **stesso loop**, ma più corto (272 commenti invece di 577) e diluito in 5 giorni.
Fuori dal loop Greta costa per run quanto Sabrina, anzi un po' meno.
I transcript del loop di Sabrina non ci sono più (pulizia sessioni), quindi i suoi dati di loop vengono solo dal DB.
Dopo il 16/12 19:55 Sabrina ha 25 run: primo prompt medio 54K contro 60K nelle 6 ore prima, 0 richieste sopra 100K.

## 7. Rimedi (non applicati), ordinati per risparmio

1. **Storico agli ultimi N messaggi per tutti gli agenti** (oggi `pk-avvio-leggero` vale solo per 3 agenti, prova di 24 h).
   - Codice: `@paperclipai/adapter-utils/dist/acpx-engine/execute.js:2467-2488`; drop-in `PK_AVVIO_LEGGERO_MESSAGGI=8`.
   - Stima: nel run 15089a21 lo storico passerebbe da 892.880 a 9.546 caratteri, cioè circa −422K token.
     Il primo prompt scenderebbe da 485K a circa 62K, sotto la soglia dei 100K.
   - A circa 0,02-0,03 $/run (costo osservato dei run normali con 45-77K di prompt), i 461 run del loop
     sarebbero costati **circa 10-14 $ invece di 140,84 $ (−127/131 $)**. Su Sabrina il risparmio sarebbe una quota dei 17,76 $.
   - Limite: resta il blocco «evidence/recoveryOutcomes», cresciuto fino a 33K caratteri (circa 16K token).
2. **Interrompere il ping-pong disposition_repair ↔ blockers_resolved** (risveglio 1-2 s dopo la fine del run).
   - Il freno attuale `paperclip-freno-loop.py` interviene oltre 15 run/ora sullo stesso ticket con una pausa di 3 h.
     Simulato sui tempi reali di KRE-22720: **442 → 180 run, 140,84 → 68,68 $ (−72 $)**. Da solo dimezza il danno.
   - Con una soglia più bassa, per esempio 6/h, o un tetto di N risvegli automatici al giorno per ticket, si scende ancora. Stima non simulata.
   - Il filtro «nessuna azione» non basta come freno: lo scarto viene riattivato da `issue_recovery_action_restored` (vedi `A-patch-dist.md:35`, loop KRE-24695).
3. **Dare alla segretaria un modo valido di dire «aspetto il cliente»**: monitor/ATTESA tipizzata.
   È la causa a monte: Greta in quei run scriveva che il monitor dava 404 e che `blocked` era rifiutato.
   Risparmio: previene il loop, cioè gli stessi 140 $ su un nuovo caso. Si stima dal caso, non si simula.
4. **nucleo.md letto a ogni run** (AGENTS.md riga 1).
   - 41.420 B, circa 4,6K token per run in media, ripetuti nelle circa 6 richieste del run (in gran parte lette dalla cache).
   - Ordine di grandezza: circa 10% dei token di un run normale. In $ è meno di 1 $/settimana, perché i run normali costano in tutto circa 5-6 $/settimana.
5. **Parte fissa**: tool non necessari (Agent, ListAgents, Write/Edit: 23,6K caratteri, circa 10K token) e CLAUDE.md già dimezzato oggi.
   Risparmio massimo: meno di 2 $/settimana (stessa base di 5-6 $).
6. **AGENTS.md più corto**: irrilevante (1,1K token).

## Limiti

- Effetto dell'avvio leggero su Greta: non misurabile ora. Non ci sono run né wake dopo le 19:55 (verificato alle 22:14).
- Su 922 run, 140 sono senza transcript: run cancellati o senza sessione, 67 dei 75 cancellati non hanno usage. I totali in $ vengono dal DB e li comprendono.
- Il costo dei rimedi 1 e 3 è una stima: il costo per run del loop accorciato è preso dai run normali osservati, non da un run reale.
