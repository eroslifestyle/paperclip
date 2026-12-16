# Audit C: query di costo $/h Paperclip (16/12/2026, sola lettura)

Cosa ho controllato: `script/{confronto2,prove-agenti,confronto,comm,ev,export*}.sql`, `aggrega.py`, `avvio.py`, `blob.py`, `cause.py`, `netto.py`, `report.py`.
Fonti: DB :54329 (`heartbeat_runs`), transcript `~/.paperclip/claude-agenti-config/projects/**.jsonl` e listino del gestionale `PragmaKreative/gestionale/scripts/ai/registro_contenuti/costi.py:17-23`.
Query di prova in `/tmp/audit_c/` (q1…q9, `ttl.py`, `zero_scan.py`, `confronto2-corretto.sql`, `prove-agenti-corretto.sql`).

## Verdetto

**Il listino delle query è sbagliato: è quello di Opus 4 e Haiku 4.5, ma girano i modelli 5.5.** Per questo tutti i $/h sono gonfiati di circa 3 volte e il peso di Opus risulta sovrastimato.
- L'obiettivo «20-30 $/h del 07-09/12» con il listino vecchio vale 24,5 $/h. Con il listino corretto è **9,3 $/h**; il costo che la CLI calcola da sé (`costUsd`) dà 10,5.
- 16/12 15:18-19:55: da 77,1 a **19,6 $/h**. Il rapporto con l'obiettivo scende da 3,15x a **2,1x**.
- I riferimenti 29,2 e 25,6 $/h vengono dalla finestra 15:18-19:55 di 4,62 h, non dalle 19,9 h. Con i prezzi giusti diventano **5,8 e 5,3 $/h**.
- Il listino corretto coincide entro il 5-10% con `usage_json.costUsd`, il costo che la CLI di Claude Code calcola da sola (provider_reported), giorno per giorno.

## Elenco bug

| ID | Gravità | File:riga | In breve |
|---|---|---|---|
| C1 | CRITICA | confronto2.sql:9-11 · prove-agenti.sql:13-15 · confronto.sql:10-12 · prices.json usato da aggrega.py:7,170, cause.py:4-10, report.py:199-207 | Listino Opus 4 / Haiku 4.5 al posto dei 5.5: costo ×3,1 su 07-13/12 |
| C2 | ALTA | stesse righe | Opus scrive il 55-70% della cache a 1 h (8 $/M, non 5): serve un prezzo misto oppure `costUsd` |
| C3 | ALTA | prove-agenti.sql:5-6 | Finestre non confrontabili: base 00:00-19:55 contro riferimento 15:18-19:55; la prova parte alle 20:38 per tutti invece che alle 19:55 per Sabrina, Greta e Medico |
| C4 | MEDIA | obiettivo e memoria | L'obiettivo 20-30 $/h e il «71% del costo a VideoEditor+MotionDesigner» sono in unità del listino vecchio (56% col listino corretto) |
| C5 | MEDIA | confronto2.sql:12,15,18 · prove-agenti.sql:18-19 · confronto.sql:14,18,20 | run_ora, usd_run, pct_na e input_k_run contano anche i run a 0 token (gemini adapter_failed, cancellati) |
| C6 | MEDIA | confronto2.sql:5 | «17/12 intero» divide sempre per 24 h: durante il 17/12 il $/h risulta sottostimato |
| C7 | MEDIA | netto.py:14 · aggrega.py:186 | «dopo» = stato dell'ultimo evento anche se vuoto (4.476 run); checkout in_progress contato come avanzamento (269 run) |
| C8 | BASSA | tutte le query | Run con modello vuoto o a 0 token: spesa nascosta di circa 31 $ trovata nei transcript (07-16/12) |
| C9 | BASSA | confronto2.sql:4 · prove-agenti.sql:6-7 | Finestra «ora»: i run in corso valgono 0 finché non chiudono; fuso orario preso dalla sessione |
| C10 | BASSA | — | Haiku: `costUsd` della CLI ≈ 3 volte il listino 5.5 (fascia oltre 100K?) (non verificato) |
| C11 | BASSA | (nessuna correzione) | inputTokens trattato tutto come cache scritta: corretto, l'input non in cache è 0,03-0,24% |
| C12 | BASSA | avvio.py:11-12,32-38 | Cache per sessione: i run con sessione riusata ereditano i dati di avvio della sessione |
| C13 | BASSA | report.py:232-234,249-250,276,315-329,379 | Numeri scritti a mano (97%, 115.000, 18→40%, 150.000), etichetta «09-15/12» fissa, giorno 16/12 parziale nella media, nota listino falsa |
| C14 | BASSA | prove-agenti.sql:20 | `string_agg` include il modello vuoto (",haiku") |

---

## C1. Listino sbagliato (CRITICA)

**Prova 1: modelli reali.** Gli alias del DB corrispondono nei transcript a `claude-*-5-5`, cioè a ogni `message.model` distinto per `message.id`. File toccati fra il 07 e il 14/12:
```
claude-sonnet-5-5 msg 24589 · claude-opus-5-5 msg 8464 · claude-haiku-5-5 msg 2972 · claude-fable-5-1 msg 187 · claude-haiku-4-5-20251001 msg 5
```
DB, ultimi 10 giorni (`select usage_json->>'model', count(*) ...`):
```
sonnet 7809 · haiku 4040 · opus 1264 · gemini-4-hydrogen-medium 538 · (vuoto) 476 · claude-sonnet-5-5 129 · claude-haiku-5-5 123 · chatweb/qwen4-max 42 · claude-fable-5-2 38 · chatweb/deepseek 19 · lfm-local 4 · mixed 2 · claude-opus-5-5 1 · gemini-…-high 1
```
Gli agenti configurati con `claude-haiku-4-5` (17) non hanno girato nel periodo 07-13/12 (`usage model × adapter_config`: nessuna riga 4-5).

**Prova 2: listino ufficiale** (`costi.py:17-23`, claude.com/pricing al 24/10/2026), in $/M: input, cache scritta 5m, cache letta, output.

| Modello | Listino nelle query | Listino ufficiale | Errore |
|---|---|---|---|
| Opus 5.5 | 18,75 / 1,5 / 75 | 5 / 0,20 / 20 | ×3,75 / ×7,5 / ×3,75 |
| Sonnet 5.5 | 3,75 / 0,3 / 15 | 2,5 / 0,10 / 10 | ×1,5 / ×3 / ×1,5 |
| Haiku 5.5 | 1,25 / 0,1 / 5 | 0,125 / 0,01 / 0,5 | ×10 |
| Fable 5.1 | 12,5 / 1 / 50 | 12,5 / 0,25 / 50 | lettura ×4 |

Il token-ledger `prices.json` ha gli stessi valori vecchi (`opus` 15/75/1,5/18,75, `haiku` 1/5/0,1/1,25), quindi l'errore passa anche in `aggrega.py`, `cause.py` e `report.py`. Lo conferma la nota in `report.py:379`: «non verificati sul listino ufficiale».

**Prova 3: riscontro con il costo calcolato dalla CLI** (`usage_json.costUsd`, `pricingProvenance.source=provider_reported`), 07-13/12:
```
sonnet  cli 1651 $ · listino 5.5 1543 $ · listino vecchio 2910 $
opus    cli 1134 $ · listino 5.5 (5m) 943 $ / con 1h 1145 $ · vecchio 4879 $
haiku   cli  138 $ · listino 5.5 43 $ · vecchio 429 $
```

### Prima e dopo la correzione, 07-13/12 (output letterale di q5)

| Giorno | $/h vecchio | $/h 5.5 (5m) | $/h 5.5 + Opus 1h | $/h CLI costUsd | Totale vecchio | Totale nuovo | % Opus vecchio → nuovo |
|---|---|---|---|---|---|---|---|
| 07/12 lun | 31,9 | 12,3 | 12,5 | 12,7 | 766 | 300 | 40 → 20 |
| 08/12 mar | 22,2 | 8,9 | 9,1 | 9,2 | 532 | 217 | 26 → 14 |
| 09/12 mer | 19,4 | 6,1 | 6,2 | 9,5 | 466 | 150 | 54 → 32 |
| 10/12 gio | 50,4 | 13,6 | 14,3 | 15,0 | 1209 | 343 | 70 → 51 |
| 11/12 ven | 49,9 | 13,7 | 14,4 | 14,8 | 1197 | 345 | 67 → 48 |
| 12/12 sab | 68,4 | 22,5 | 23,5 | 24,6 | 1641 | 564 | 56 → 37 |
| 13/12 dom | 103,6 | 29,7 | 31,5 | 37,5 | 2486 | 755 | 65 → 48 |
| **07-13 totale** | **49,4** | 15,3 | **15,9** | 17,6 | 8298 | **2675** | 59 → 39 |

Finestre di decisione (q8):

| Finestra | $/h vecchio | $/h nuovo | % Opus vecchio → nuovo | pct_na su tutti i run → solo run con token |
|---|---|---|---|---|
| 07-09/12 (obiettivo) | 24,5 | **9,3** | 39 → 21 | 9,3 → 10,1 |
| 13/12 | 103,6 | 31,5 | 65 → 48 | 15,5 → 16,3 |
| 16/12 15:18-19:55 | 77,1 | **19,6** | 81 → 66 | 13,0 → 13,4 |
| 16/12 19:55-21:30 | 51,1 | 16,4 | 65 → 46 | 19,5 → 20,2 |

**Correzione da usare in tutte le query.** Sostituisce i tre `case` pw, pr e po con un unico costo; il ramo `haiku-4-5` va messo prima di `haiku`:
```sql
case when m like '%haiku-4-5%' then cw*1.25+cr*0.1+o*5
     when m like '%opus%'   then cw*6.64+cr*0.2+o*20      -- 6.64 = 45% a 5 $ (5m) + 55% a 8 $ (1h), vedi C2
     when m like '%sonnet%' then cw*2.5 +cr*0.1+o*10
     when m like '%haiku%'  then cw*0.125+cr*0.01+o*0.5
     when m like '%fable%'  then cw*12.5+cr*0.25+o*50
     else 0 end/1e6 as usd
```
Come controprova, aggiungere sempre la colonna `sum(coalesce((usage_json->>'costUsd')::numeric,0))`.

Python (aggrega.py e cause.py): dopo il caricamento di `PRICES`, in aggrega.py:8 e in cause.py:4, non toccare `prices.json` globale, che usano anche ledger e widget (non verificato chi altro):
```python
LISTINO_55 = {  # costi.py gestionale 24/10/2026; Opus: cache scritta mista 5m/1h misurata sui transcript
    'opus':   {'input': 4.0,  'cache_write': 6.64,  'cache_read': 0.20, 'output': 20.0},
    'sonnet': {'input': 2.0,  'cache_write': 2.5,   'cache_read': 0.10, 'output': 10.0},
    'haiku':  {'input': 0.10, 'cache_write': 0.125, 'cache_read': 0.01, 'output': 0.5},
    'fable':  {'input': 10.0, 'cache_write': 12.5,  'cache_read': 0.25, 'output': 50.0},
    'haiku-4-5': {'input': 1.0, 'cache_write': 1.25, 'cache_read': 0.10, 'output': 5.0},
}
PR = {**PR, **LISTINO_55}
ORDER = ['haiku-4-5' if k == 'haiku' else k for k in ORDER]
ORDER.insert(ORDER.index('haiku-4-5') + 1, 'haiku')
```
In cause.py, `costo()` legge `P['prices']` e `P['_order']`: applicare lo stesso override a `P`. In report.py:379 la nota sul listino va sostituita.

## C2. Cache a 1 h su Opus (ALTA)

Dati dai transcript, messaggi distinti per `message.id` (`/tmp/audit_c/ttl.py`):
```
07-13/12  claude-opus-5-5 cw 36826344 = 5m 16682037 + 1h 20144307 (pct1h=54.7) · sonnet pct1h=0.0 · haiku pct1h=0.0
16-17/12  claude-opus-5-5 cw 10632328 = 5m 3137855 + 1h 7494473 (pct1h=70.5) · sonnet pct1h=0.6
```
Il DB non separa 5m e 1h. La scrittura a 1 h costa 2 volte l'input base, cioè 8 $/M per Opus 5.5: è la regola standard Anthropic, ma nel gestionale non c'è (non verificato). Prezzo misto: **6,64 $/M** su 07-13/12 e **7,12 $/M** sul 16/12.

Con un prezzo fisso, i periodi in cui Opus usa più cache a 1 h risultano sottostimati. Il 16/12 lo scarto è di circa il 4% del costo Opus. In alternativa usare `costUsd`, che è per run e include già la differenza.

## C3. prove-agenti: basi orarie sbagliate (ALTA)

Prova (q7, listino vecchio, così da ritrovare i numeri citati):
```
VideoEditor    15:18-19:55 | 16 run | usd 134.8 | ore 4.62 | usd_h_fin 29.2   ← riferimento 29,2
MotionDesigner 15:18-19:55 | 16 run | usd 118.3 | ore 4.62 | usd_h_fin 25.6   ← riferimento 25,6
VideoEditor    00-19:55    | 56 run | usd 349.0 | ore 19.92 | usd_h_fin 17.5
MotionDesigner 00-19:55    | 34 run | usd 168.0 | ore 19.92 | usd_h_fin 8.4
```
- La base giusta dei riferimenti è la finestra **15:18-19:55 (4,62 h)**, non le ore attive. Con le ore attive i valori sarebbero 45,1 e 60,5.
- prove-agenti confronta la notte più il giorno (19,9 h) con la sera (dalle 20:38): le due finestre non sono confrontabili.
- La finestra «dopo prova» parte alle 20:38 anche per Sabrina, Greta e Medico, attivi dalle 19:55. I loro run fra 19:55 e 20:38 non stanno in nessuna finestra: Medico ha 6 run dalle 19:55 contro 3 dalle 20:38.
- Campione troppo piccolo: MotionDesigner ha 1 run dopo la prova, VideoEditor 0 dalle 20:38 (output qui sotto). Prima di 12-24 h non si può decidere.

Output della versione corretta (`/tmp/audit_c/prove-agenti-corretto.sql`, listino 5.5, finestre per agente, ore attive come unione degli intervalli, medie solo sui run con token):
```
agente | periodo | run | run_tok | ore | ore_attive | usd | usd_ora | usd_ora_attiva | cli_ora | usd_run
Medico | 2a) 16/12 00:00-prova | 26 | 24 | 19.92 | 0.31 | 11.9 | 0.60 | 38.81 | 0.72 | 0.495
Medico | 3) 16/12 dopo prova | 6 | 6 | 1.62 | 0.19 | 3.5 | 2.18 | 18.34 | 2.54 | 0.589
MotionDesigner | 2b) 16/12 15:18-19:55 | 16 | 16 | 4.62 | 1.95 | 24.2 | 5.25 | 12.41 | 6.32 | 1.516
MotionDesigner | 3) 16/12 dopo prova | 1 | 1 | 0.90 | 0.02 | 0.4 | 0.39 | 14.72 | 0.68 | 0.353
Sabrina | 2a) 16/12 00:00-prova | 301 | 252 | 19.92 | 2.99 | 3.1 | 0.15 | 1.03 | 0.19 | 0.012
Sabrina | 3) 16/12 dopo prova | 21 | 19 | 1.62 | 0.44 | 0.3 | 0.16 | 0.58 | 0.16 | 0.014
VideoEditor | 2b) 16/12 15:18-19:55 | 16 | 16 | 4.62 | 2.99 | 26.8 | 5.81 | 8.97 | 6.66 | 1.677
(VideoEditor: nessun run dopo 20:38; Greta: nessun run dopo 19:55)
```
Testo completo della query corretta: `/tmp/audit_c/prove-agenti-corretto.sql`. Le differenze sono queste:
```sql
with ag(agente, da_prova) as (values ('VideoEditor','2026-12-16 20:38+01'::timestamptz),('MotionDesigner','2026-12-16 20:38+01'),
   ('Sabrina','2026-12-16 19:55+01'),('Greta','2026-12-16 19:55+01'),('Medico','2026-12-16 19:55+01')),
f as (select agente, nome, da, a from ag cross join lateral (values
  ('1) 07-13/12','2026-12-07 00:00+01'::timestamptz,'2026-12-14 00:00+01'::timestamptz),
  ('2a) 16/12 00:00-prova','2026-12-16 00:00+01',da_prova),
  ('2b) 16/12 15:18-19:55','2026-12-16 15:18+01','2026-12-16 19:55+01'),
  ('3) 16/12 dopo prova',da_prova,least(now(),'2026-12-17 00:00+01')),
  ('4) 17/12','2026-12-17 00:00+01',least(now(),'2026-12-18 00:00+01'))) v(nome,da,a) where a > da)
-- ore attive: extract(epoch from (select sum(upper(x)-lower(x)) from unnest(range_agg(tstzrange(s, greatest(e,s)))) x))/3600
-- medie: sum(usd)/nullif(count(*) filter (where cw+cr+o>0),0) ; avg(cw) filter (where cw+cr+o>0)
```
Criterio di decisione consigliato: confrontare **$/run** e **$/ora attiva** sulla stessa fascia oraria di giorni confrontabili, con almeno 15-20 run per agente. Il $/h di finestra dipende da quanti ticket arrivano.

## C4. Obiettivo in unità sbagliate (MEDIA)

«07-09/12 tra 20 e 30 $/h» (memoria `project_paperclip_patch_20261216.md`) vale 24,5 $/h solo con il listino vecchio. L'obiettivo corretto è **9,3 $/h** a listino 5.5, oppure **≈10,5 $/h** con `costUsd`.

Peso di VideoEditor e MotionDesigner nella finestra 15:18-19:55: (134,8+118,3)/356 = **71%** col listino vecchio, (26,8+24,2)/91 = **56%** con quello nuovo (q7, q8). Il risparmio del passaggio da Opus a Sonnet è sovrastimato: col listino vecchio Opus costa 5 volte Sonnet, con il 5.5 circa 2-2,7 volte.

## C5. Denominatori con i run a 0 token (MEDIA)

Prova (confronto2 originale contro la versione corretta):
```
09/12: run 975, run con token 754 (210 falliti gemini adapter_failed) · pct_na 7.9 → 10.2
10/12: run 1494, run con token 1155 (324 falliti) · pct_na 8.0 → 10.4
```
- `run_ora`, `usd_run`, `pct_na` (confronto2.sql:12,15,18) e `input_k_run`/`cache_m_run` (prove-agenti.sql:18-19) contano anche i run a 0 token, che arrivano fino al 23% del giorno.
- pct_na va letto con cautela anche per un altro motivo: dal 16/12 il filtro `pk-nessuna-azione` sopprime i risvegli dopo un «nessuna azione». Il valore scende per costruzione, non perché il comportamento sia cambiato.

Correzione: `count(*) filter (where cw+cr+o>0)` come denominatore; vedi `/tmp/audit_c/confronto2-corretto.sql`.

pct_opus (confronto2.sql:17) è calcolato bene come quota di costo, ma dipende dal listino: sul 16/12 passa da 81 a 66.

## C6. «17/12 intero» senza least(now()) (MEDIA)

`confronto2.sql:5`: `a = '2026-12-17 00:00+01'+1 giorno`, fisso. Durante il 17/12 la divisione per 24 h sottostima il $/h in proporzione alle ore non ancora passate: alle 06:00 il valore è un quarto del reale.

Correzione: `least(now(), '2026-12-18 00:00+01'::timestamptz)` più `where f.a > f.da`, come in prove-agenti.sql:7.

## C7. netto.py: stato «dopo» (MEDIA)

`netto.py:14`: `dopo=u[-1][1]` prende lo stato dell'ultimo evento del run anche quando `details.status` è vuoto. Prova su `/tmp/analisi-pc/ev.tsv`:
```
run con eventi 39791 · ultimo evento senza status 4476 · di cui con status valido prima 201
```
Inoltre un run che fa solo la presa in carico (todo → in_progress) risulta «avanzamento» (aggrega.py:186): **269 run** senza produzione né bloccanti. Il report gonfia gli «avanzamenti» e sottostima gli «a vuoto».

Correzione:
```python
u=[e for e in sorted(byrun.get(rid,[]))]
st_validi=[s for _,s,_ in u if s and s!='in_progress']
dopo=st_validi[-1] if st_validi else ''
```

## C8. Run con modello vuoto o a 0 token (BASSA)

Ultimi 10 giorni: 476 run con modello vuoto, tutti con 0 token. Si dividono così:
- `cancelled/provider_limit_wait` 240 (0 s);
- `legacy_disposition_repair_suppressed` 116;
- `provider_session_open_rejected` 46 (108 s di media);
- `continuation_task_ownership_changed` 40;
- `process_lost` 12.

Ci sono poi run con modello valorizzato ma 0 token che sono rimasti aperti a lungo: `opus cancelled` 4 run da 7.415 s di media, `opus process_lost` 22 da 687 s, `sonnet acpx_turn_failed` 37 da 395 s.

Spesa nascosta trovata nei transcript per i run `claude_local` a 0 token oltre 30 s dal 07/12 (`/tmp/audit_c/zero_scan.py`, messaggi nella finestra del run, deduplicati per `message.id`):
```
run 198 con messaggi trovati 26 msg 608 · process_lost 20.82 $ · acpx_turn_failed 10.08 $ · TOTALE USD nascosti (listino 5.5) 31.3
```
Pesa meno dell'1% del periodo (circa 3.000 $ a listino 5.5). Per gli altri 172 run il transcript non c'è o non si trova (non verificato). Il modello si ricava da `agents.adapter_config->>'model'`. Attenzione: non sempre coincide con il modello del run, per esempio ci sono 361 run `opus` su agenti configurati `claude-sonnet-5-5`. Va usato solo se `usage_json.model` è vuoto.

## C9. Finestre, run in corso, fuso orario (BASSA)

- Run a cavallo dei confini, attribuiti a `started_at` (q6): 07/12 00:00 3 run, 15:18 3 run, 19:55 0, 20:38 2. Effetto trascurabile.
- I run in corso hanno `inputTokens=0` e `accountingReceiptReady=false` finché non chiudono. Alle 21:29 nella finestra «19:55-ora»: 1 in esecuzione e 3 annullati a 0. Il $/h dell'ultima ora è sottostimato: mostrare la colonna `in_corso`, oppure fermare la finestra al run concluso più vecchio fra quelli ancora aperti.
- Fuso: la sessione psql è `Europe/Rome` (`show timezone`), e i letterali `+01` sono corretti per dicembre. Le etichette `to_char(d,'DD/MM Dy')` però dipendono dalla sessione: aggiungere `set timezone='Europe/Rome';` in testa alle query.
- Divisione per le ore: corretta in tutte le finestre chiuse (24 h, 4,62 h).

## C10. Haiku: la CLI costa circa 3 volte il listino (BASSA, non verificato)

q9: haiku fascia 200k-1M: CLI 107,2 $ contro 29,2 $ a listino 5.5. Sonnet e Opus invece tornano entro 5-20%. Possibile causa: la fascia «prompt oltre 100K» di Haiku 5.5 (`costi.py:16` copre solo ≤100K) (non verificato). Peso: 138 $ su circa 2.960 $ di CLI nella settimana.

## C11. inputTokens come cache scritta: corretto (BASSA, nessuna correzione)

- Transcript SocialManager: `input 4 + cache_creation 36312 = 36316 = inputTokens` del DB, cached 52804 = DB.
- Transcript MotionDesigner: `18 + 100911 = 100929 = inputTokens`.
- `rawInputIncludesCached=false` su tutti i run.
- Input non in cache: 0,06% (Sonnet), 0,24% (Opus), 0,03% (Haiku) dei token scritti. Errore trascurabile.

## C12. avvio.py: doppio conteggio delle sessioni riusate (BASSA)

`avvio.py:11-12` mette in cache `analizza()` per file di sessione. Righe 32-38: ogni run con lo stesso `sid` somma di nuovo il primo messaggio e la prima `usage` della sessione, non quelli del proprio avvio. L'effetto è proporzionale ai run con `sessionReused`, circa il 3% secondo il report (non ricalcolato). Correzione: contare ogni `sid` una volta sola (`if sid in visti: continue`) oppure tagliare il transcript per `timestamp ≥ started_at` del run.

## C13. report.py: valori scritti a mano (BASSA)

- Righe 249, 250, 261, 315, 318, 329: 97%, 115.000 caratteri, 18% → 40%, 150.000 sono testo fisso e non vengono ricalcolati a ogni esecuzione.
- Riga 276: l'etichetta «09-15/12» è legata a `giorni[-8:-1]` (riga 233) ed è corretta solo se l'export è del 16/12.
- Riga 232: `media_g` divide per il numero di giorni presenti e conta il 16/12 parziale come giorno intero.
- Righe 254 e 262: la quota Opus dipende da C1.
- Riga 379: la nota sul listino va corretta.

## C14. Colonna modelli (BASSA)

`prove-agenti.sql:20`: `string_agg(distinct split_part(m,'[',1), ',')` mostra ",haiku" quando c'è il modello vuoto. Correzione: `nullif(split_part(m,'[',1),'')`.

---

## Non verificato

- Prezzo della cache a 1 h = 2 volte l'input (8 $/M per Opus 5.5): regola standard, assente dal listino del gestionale.
- Fascia di Haiku 5.5 oltre 100K prompt.
- Spesa reale dei 172 run a 0 token senza transcript.
- Chi altro usa `token-ledger/prices.json` prima di correggerlo alla fonte.
- Il listino del gestionale (24/10/2026) l'ho preso per buono come indicato nel brief: non l'ho riscontrato su claude.com/pricing.

Nessun file esistente modificato, nessuna scrittura nel DB, nessuna query su activity_log.
