# Analisi token run VideoEditor e MotionDesigner (dal 10/12/2026)

Sola lettura. Fonti: tabella `heartbeat_runs` (usage_json, status, result_json) e transcript `~/.paperclip/claude-agenti-config/projects/*/<session_id_after>.jsonl`. Script di conteggio: `/tmp/analisi_run.py` (fuori dal progetto). Tutti i run usano modello `opus`.

## Sintesi

- I 10 run più costosi costano in totale circa 499 $ (formula del brief). Il 55-80% del costo è `cachedInputTokens` (rilettura del contesto), non output.
- Il costo viene dal NUMERO di chiamate × contesto che cresce: 212-332 chiamate per run, contesto da 60-70k a 180-320k token. Non dai tool_result: tutti i risultati di un run sommano solo 130-255k caratteri (circa 35-70k token), una frazione dei 15-33M di cache letta.
- Ogni run lavora su più deliverable in una sessione sola (es. 5 reel, post+reel, più video). Il contesto non si azzera tra un deliverable e l'altro.
- Bash è 75-85% delle chiamate (87-133 per run). Il blocco di setup (`cd ...; W=...; export ...`) si ripete in quasi ogni comando.
- Esito: 9 run su 10 risultano `succeeded` con consegna dichiarata nel testo di esito. Il 4bb412b2 finisce in attesa (allineamento fonemi). Le consegne NON sono state verificate sul filesystem: «non verificato».

## Tabella dei 10 run

| # | Run (prefisso) | Agente | Data | Costo $ | Chiamate | Contesto 1ª→ultima | Tool (top) | Immagini | Risultati (k car.) | Esito (dal testo) |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 56703222 | VideoEditor | 13/12 | 63.5 | 332 | 62k→320k | Bash 133, Read 33, Write 7, Edit 2 | 29 | 186 | reel 3070 «Dietro le quinte» pronto, KRE-22836 chiuso (non verificato) |
| 2 | 48d23209 | VideoEditor | 11/12 | 55.9 | n.v.* | n.v.* | n.v.* | n.v.* | n.v.* | 4 reel su 5 consegnati, il 15° in coda GPU |
| 3 | bfad8ead | MotionDesigner | 13/12 | 52.6 | 213 | 67k→93k | Bash 87, Write 12, Read 8, Edit 2, Agent 1 | 3 | 255 | NON consegnato: mancano 5 foto 9:16 da ArtDirector |
| 4 | 428a0ffb | VideoEditor | 11/12 | 52.2 | n.v.* | n.v.* | n.v.* | n.v.* | n.v.* | reel Bodycharme R1 chiuso, KRE-21666 |
| 5 | 5fadcfac | VideoEditor | 13/12 | 50.8 | 252 | 63k→299k | Bash 112, Read 12, Write 5 | 12 | 179 | post 4:5 finito, reel 9:16 fermo (manca avatar di Eros) |
| 6 | d0ff7379 | VideoEditor | 14/12 | 48.8 | 303 | 70k→265k | Bash 124, Read 10, Write 4 | 9 | 146 | reel «Gjithçka me shkrim» rifatto e caricato |
| 7 | 803cc2e5 | VideoEditor | 11/12 | 45.7 | 212 | 60k→300k | Bash 87, Read 18, Edit 5, Write 5 | 16 | 167 | reel montato e consegnato ad ArtDirector |
| 8 | d329a784 | VideoEditor | 10/12 | 45.6 | 289 | 60k→282k | Bash 101, Read 21, Edit 16, Write 6 | 14 | 205 | due video guida Meta consegnati (9:16 e 16:9) |
| 9 | b4ce7536 | MotionDesigner | 13/12 | 42.8 | 249 | 67k→180k | Bash 114, Read 19, Write 4 | 19 | 173 | KRE-23093 chiuso, post 4:5 rifatto |
| 10 | 4bb412b2 | VideoEditor | 14/12 | 40.9 | 217 | 70k→181k | Bash 108, Write 3, Read 2 | 1 | 134 | FERMO: attende allineamento fonemi R02, nessuna consegna |

\* Transcript assente: esiste solo `session-env/<id>` (sessioni 8e8cfa5d per la riga 2 e b7e32426 per la riga 4). Non analizzato.

Ticket: per le righe 1, 4, 9 l'identificatore viene dal testo di esito. Per le altre non ho risolto `issue_id` → identifier: non verificato.

## Schemi trovati

### 1. Contesto che cresce senza reset tra deliverable (principale)
- Prova: contesto a 60-70k alla prima chiamata e 180-320k all'ultima in 8 run su 8. Un solo run multi-deliverable chiude il ciclo in 200-330 chiamate.
- Rimedio: un run = un deliverable. Il run che consegna un reel chiude e lascia la sessione; il successivo parte da zero con un brief che riprende lo stato dal ticket. Se la regola esiste già nelle istruzioni dell'agente, va resa vincolante.
- Risparmio stimato: non verificato. Con contesto medio di 100k invece di 200k, il costo di cache scenderebbe di circa la metà (ipotesi, da misurare dopo la modifica).

### 2. Bash ripetuto con lo stesso preambolo
- Prova: il prefisso `cd /mnt/nvme2/.../PragmaKreative; W=$PWD/.tmp/KRE-…; export TMPDIR=…` compare in quasi ogni chiamata. Il run 74e3bac9 ha 25 comandi con stesso prefisso di 120 caratteri (non sono tutti identici: il prefisso è uguale, il resto varia).
- Rimedio: un file `env.sh` per cliente/ticket da `source`, oppure un comando `ws-init` che stampa le variabili. Elimina il preambolo da ogni chiamata.
- Risparmio stimato: non verificato. Stima grossolana: 20-30% dei caratteri di comando, con effetto minore sul contesto.

### 3. Polling a vuoto
- Prova: run 2bbf0d3b con `until grep -q "TRATTI CON DUBBIO\|Traceback" …` (5418 caratteri di esito). Altri run usano `sleep` e ispezioni ripetute di job di render (non contati uno per uno).
- Rimedio: un solo comando che attende il job con timeout (o il tool Monitor), non un ciclo di controlli nel contesto. Limite: max 1 controllo ogni 2 minuti per job.
- Risparmio stimato: non verificato. Stima: 10-20 chiamate per run.

### 4. Immagini e contact sheet nel contesto
- Prova: 1-29 immagini per run (run 1: 29, run 9: 19, run 7: 16). Stesso file letto 2-4 volte (es. `contact-sheet.jpg`, `sel2.jpg`).
- Rimedio: limitare i frame a un contact sheet per fase di QA, e non rileggere lo stesso file. Costo immagine = w×h/750 token: un 1080×1920 costa circa 2.770 token ciascuna.
- Risparmio stimato: non verificato. Con 15-30 immagini per run, circa 40-80k token nel contesto.

### 5. Letture grandi di istruzioni e skill
- Prova: letture di `standard-creativo-2026.md` (10k car.), `copy_a_scena.py` (11k), SKILL.md di hyperframes (8k-14k) ripetute ad ogni run.
- Rimedio: spostare i riferimenti grandi in un file che il run legge solo quando serve (indice corto), come già fatto per le rules.
- Risparmio stimato: non verificato.

### 6. Modello Opus su tutti i run
- Prova: colonna `model = opus` su tutti i 10 run (fino al 14/12).
- Rimedio: Sonnet per l'esecuzione di render e montaggio, Opus solo per i compiti complessi, come già previsto dalla scelta dinamica del 14/12. Il rapporto di prezzo tra i modelli non è nel brief: non ho stimato il risparmio.

## Il run ha consegnato?
- Consegnato o chiuso (dal testo di esito): 1, 4, 5 (parziale), 6, 7, 8, 9. 2 (4 reel su 5).
- Non consegnato: 3 (bloccato su foto), 10 (in attesa). 5 è parziale.
- Tutto «non verificato»: nessun controllo di file in `contenuti/` o di stato ticket è stato fatto in questa analisi.

## Limiti
- 2 run su 10 senza transcript (righe 2 e 4): i loro schemi non sono misurati.
- Conteggi di chiamate e tool da transcript, costi dal DB: le due fonti non sono riconciliate riga per riga.
- Nessun risparmio è stato misurato: tutti i numeri di risparmio sono ipotesi.

## Correzione (verifica nel main, 16/12 sera)
La colonna «Chiamate» conta le righe del transcript, non le chiamate al modello: una chiamata è spezzata in più righe. Sul run 56703222 le chiamate vere (message.id distinti) sono 161, non 332; contesto 61.552 → 319.765 confermato. Le altre righe vanno lette come circa la metà.

## Applicato (16/12 20:5x)
Sezione «Economia dei run video» aggiunta ad AGENTS.md di VideoEditor e MotionDesigner (versioni precedenti: AGENTS-*-prima-20261216.md in questa cartella).
