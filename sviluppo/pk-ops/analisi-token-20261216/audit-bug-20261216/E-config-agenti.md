# Audit E: configurazione dei 5 agenti, AGENTS.md e CLAUDE.md (16/12/2026, 21:30, sola lettura)

Alias usati: `AG=/home/mrxxx/.paperclip/instances/default/companies/8c8b98d0-d9ad-4ef5-a1c6-76d389a431ed/agents`, `PC=/home/mrxxx/.paperclip/cli/installs/npm/2026.1202.0/node_modules/@paperclipai`.
VE = VideoEditor `6aa5dc34`, MD = MotionDesigner `dffdec93`.

## Esito dei controlli richiesti (cosa è risultato a posto)

| Controllo | Esito | Prova |
|---|---|---|
| `maxRawInputTokens` 300000 su Sabrina, Greta e Medico | OK, posto giusto: `agents.runtime_config.heartbeat.sessionCompaction` | `adapter-utils/dist/session-compaction.js:119-133` lo legge da `runtime.heartbeat.sessionCompaction`. Nelle run arriva davvero: `usage_json.sessionRotationReason` = «session raw input reached 672,244 tokens (threshold 300,000)» (Sabrina 20:03) |
| Revisioni delle modifiche | OK, fatte via API | `agent_config_revisions`: Sabrina `a3c7dbf1…`, Greta `a1eadda9…`, Medico `6e781815…` (19:49, before 150000 → after 300000); VE `4faaafdd…`, MD `1f90e138…` (20:38, opus/10800 → sonnet/2700) |
| Diff tra la config attuale e i backup | Cambiati solo `model` e `timeoutSec` (VE, MD) e `maxRawInputTokens` (3 agenti). Nessuna chiave in più, nessun nome sbagliato | diff JSON da `agents.adapter_config` e `runtime_config` |
| `model` per claude/acpx | Letto da `adapterConfig.model` (`acpx-engine/execute.js:1339`), passato all'avvio via env (`:2128-2136`) | La run MD delle 21:19 ha `usage_json.model=sonnet` e la trascrizione `b2ac7663…jsonl` riporta Sonnet |
| `timeoutSec` | Letto da `adapterConfig.timeoutSec` (`execute.js:1357`, `execution-target.js:184-191`) e applicato a tutta la sequenza di turni (`execute.js:4827` `timeoutMs`) | Mai scattato dopo le 20:38: c'è stata 1 sola run video (MD, 1,4 min). VE non ha run dopo le 20:38 |
| Avvio leggero (drop-in `81-avvio-leggero.conf`) | ATTIVO nel processo vivo | `/proc/<MainPID>/environ` contiene `PK_AVVIO_LEGGERO_AGENTI` con i 3 id. Il riassunto di continuazione ora compare 1 volta nel primo prompt (7b9dc59b, 24ee615a, c623872c), prima del cambio 2 volte (20b9d6fa, 9981b5d5, 21d399cc, 3547ebe6) |
| `~/.paperclip/CLAUDE.md` nuovo caricato | OK | La trascrizione MD `b2ac7663` contiene «Contents of /home/mrxxx/.paperclip/CLAUDE.md» (una volta per richiesta) e il testo «Chiusura di ogni run». Lo stesso vale per Medico (`~/.claude/projects/…/8ecac770…jsonl`) |
| Commento di fine job pk-lavoro contro il filtro «nessuna azione» | OK: quei commenti hanno `author_user_id` valorizzato e quindi contano come «persona» | `issue_comments`: 520 commenti `[pk-lavoro] … finito` con autore utente in 5 giorni |
| Greta | Nessuna run dopo le 19:55, quindi non verificabile in esercizio | — |

## Bug

### E1 · CRITICA · Alle 03:00 la coda notturna cancella la sezione «Economia dei run video»
- **Dove**: `$AG/6aa5dc34…/instructions/AGENTS.md.prossima` (16/12 08:40, 46.588 B) e `$AG/dffdec93…/instructions/AGENTS.md.prossima` (40.731 B). Timer `pk-istruzioni-coda-notte.timer`, prossima esecuzione giovedì 17/12 alle 03:00 → `applica-istruzioni-in-coda.py` (righe 214-226: rinomina il file `.prossima`, lo valida e lo applica via PUT).
- **Prova**: il dry-run (`applica-istruzioni-in-coda.py --dry-run`, nessuna scrittura) dà `[dry-run] 6aa5dc34 applicherebbe: nuovo contenuto di 46278 caratteri` e `[dry-run] dffdec93 applicherebbe: nuovo contenuto di 40433 caratteri`. Il grep di «Economia dei run video» trova la sezione in AGENTS.md (VE r.248, MD r.208) ma 0 righe nei due `.prossima`. I `.prossima` partono dalla versione precedente alla sezione (`cmp` con il backup: differiscono già alla riga 44) e contengono ancora 2 volte «Opus».
- **Effetto**: dalle 03:00 i due agenti video perdono la sezione. Il modello Sonnet resta, ma le regole di economia spariscono senza che nessuno se ne accorga.
- **Correzione** (prima delle 03:00, scegline una):
  - A) accoda la sezione ai `.prossima`:
    `sed -n '247,253p' $AG/6aa5dc34-d8d4-4144-9d08-68d5bba417e5/instructions/AGENTS.md >> $AG/6aa5dc34-d8d4-4144-9d08-68d5bba417e5/instructions/AGENTS.md.prossima`
    `sed -n '207,213p' $AG/dffdec93-8352-4490-ab85-fedb55252303/instructions/AGENTS.md >> $AG/dffdec93-8352-4490-ab85-fedb55252303/instructions/AGENTS.md.prossima`
    Poi correggi anche nei `.prossima` le righe «Opus» (vedi E3).
  - B) sospendi la coda per questi due agenti: `mv AGENTS.md.prossima AGENTS.md.prossima.sospesa-20261216` e fai il merge a mano.

### E2 · ALTA · Il nuovo CLAUDE.md permette `in_review`, 83 AGENTS.md su 98 lo vietano
- **Dove**: `~/.paperclip/CLAUDE.md:10` («lavoro finito → `done` (o `in_review`)»). Dall'altra parte `AGENTS.md` regola 1, per esempio VE r.47: «Mai `in_review` (rifiutato senza revisore, KRE-3711)».
- **Prova**: `grep -l "Mai \`in_review\`" $AG/*/instructions/AGENTS.md | wc -l` → 83 (su 98 file). Tra questi Medico; Sabrina e Greta no. Il vecchio CLAUDE.md non parlava di `in_review`: la contraddizione nasce con lo snellimento.
- **Correzione**, nuova riga 10 di `~/.paperclip/CLAUDE.md`:
  `- Ogni run finisce con lo stato del ticket esplicito e coerente con quello che hai fatto: lavoro finito → \`done\` (\`in_review\` solo se il tuo AGENTS.md lo prevede); il prossimo passo è tuo → \`in_progress\` con il prossimo passo in una riga; aspetti qualcuno → \`blocked\` con \`ATTESA:\` o \`BLOCCO:\`. Mai lavoro fatto lasciando il ticket nello stato di partenza.`

### E3 · MEDIA · AGENTS.md video dichiara ancora Opus e fa scrivere una provenienza falsa nelle consegne
- **Dove**: AGENTS.md di VE r.8-9 e di MD r.8-9: «Giri su Opus effort high» e la riga obbligatoria «`Creato con: claude-opus-5-5, effort high`».
- **Prova**: grep riportato sopra. `adapter_config.model` vale `claude-sonnet-5-5` e la run MD delle 21:19 ha `usage_json.model=sonnet`.
- **Correzione** (in AGENTS.md e nei `.prossima`): sostituire «Giri su Opus effort high» con «Giri su Sonnet effort high» e «`Creato con: claude-opus-5-5, effort high`» con «`Creato con: claude-sonnet-5-5, effort high`».

### E4 · MEDIA · «Lascia in_progress con prossimo:» contraddice la regola 1 e la regola 19 dello stesso file
- **Dove**: VE r.249 / MD r.209 («scrivi una riga «prossimo: <contenuto>» e lascia il ticket `in_progress`»). Lo stesso file dice altro:
  - r.47 / r.86 (regola 1): chiusura solo `done` (il resto in un figlio con `parentId`) oppure `blocked`;
  - VE r.165: «un ticket lasciato `in_progress` senza via di ripresa fa partire 1-2 run di riparazione a vuoto».
- **Rischio**: la «run dopo» la avvierebbe la riparazione della disposizione (`legacy_disposition_repair`), cioè proprio lo spreco che si voleva tagliare. Cosa svegli davvero un ticket `in_progress` senza job: (non verificato).
- **Correzione**, nuovo testo del primo punto della sezione:
  `- **Un run = un contenuto.** Quando un contenuto è consegnato o passato a \`pk-lavoro\`, chiudi la run. Se nello stesso ticket ne resta un altro: crea un figlio (\`parentId\` = questo ticket, assegnato a te, stato \`todo\`, titolo «prossimo: <contenuto>») e chiudi questo come da regola 1. Un contesto che cresce da 60K a 300K token costava fino a 60 $ per run.`

### E5 · MEDIA · `maxRawInputTokens` non misura il contesto: la soglia 300K ha un effetto limitato
- **Dove**: `$PC/server/dist/services/heartbeat/run-state.js:1033-1041`. Per l'ultima run conta `inputTokens + cachedInputTokens` (perché `rawInputIncludesCached=false`), sommati su tutti i turni della run, non la dimensione della finestra.
- **Prova**: con la soglia a 300K, Sabrina ha ruotato in 9 run su 17 concluse (per esempio «995,005 tokens» alle 21:10). Medico 20:43: «2,292,147 tokens» dopo una sola run di 3,5 min. Prima, a 150K, ruotava quasi ogni run (17:00-19:11). La chiave funziona, ma qualsiasi run con più di 5-6 turni supera comunque i 300K.
- **Correzione** (decide Eros): per ruotare solo su età e numero di run, `"sessionCompaction": {"enabled": true, "maxSessionRuns": 8, "maxRawInputTokens": 0, "maxSessionAgeHours": 12}`; in alternativa una soglia alta, per esempio `"maxRawInputTokens": 1500000`. La misura del contesto vero richiederebbe una patch al codice (non verificato).

### E6 · MEDIA · Medico, agente della prova, gira su Opus senza modello fissato e con la config di `~/.claude`
- **Dove**: `agents.adapter_config` di Medico: niente `model`, `extraArgs`, `CLAUDE_CONFIG_DIR`, `CLAUDE_CODE_PROMPT_CACHE_TTL` (le altre 2 segretarie li hanno).
- **Prova**: `usage_json.model=opus` in tutte e 6 le run dopo le 19:55. La trascrizione `~/.claude/projects/…d3813834…/8ecac770…jsonl` ha `"model":"claude-opus-5-5"` ×16 e sta nella config dell'utente, non in una config dell'agente. Costo: 84,5 $ in 3 giorni (166 run).
- **Effetto**: il confronto della prova avvio leggero tra Medico e le segretarie Haiku è falsato. Medico carica settings e hook di `~/.claude` (quali hook di preciso: non verificato).
- **Correzione** (se Eros conferma che Opus non è voluto), da aggiungere ad `adapterConfig`: `"model": "claude-sonnet-5-5"`, `"extraArgs": ["--setting-sources","project,local","--settings","/home/mrxxx/.claude/config/paperclip-agent-settings-noconnettori.json"]`, `"env": {…esistente…, "CLAUDE_CONFIG_DIR": {"type":"plain","value":"/home/mrxxx/.paperclip/claude-agenti-config"}}`.

### E7 · MEDIA · `timeoutSec` 2700: una run che scade perde la sessione
- **Dove**: `acpx-engine/execute.js:4814` (`clearSession: clearSession || timedOut`, `errorCode: "acpx_timeout"`).
- **Prova**: negli ultimi 7 giorni VE ha 20 run su 368 oltre i 45 min (la più lunga 174 min), MD 1 su 184 (78 min). Con le regole nuove tutte queste sarebbero uccise e ripartirebbero da sessione vuota (bootstrap completo). Finora 0 `acpx_timeout`.
- **Correzione**: controllare ogni giorno `select count(*) from heartbeat_runs where error_code='acpx_timeout' and agent_id in ('6aa5dc34-d8d4-4144-9d08-68d5bba417e5','dffdec93-8352-4490-ab85-fedb55252303')`; se è > 0, `"timeoutSec": 3600`.

### E8 · BASSA · Il backup della config video non si può ripristinare così com'è
- **Dove**: `prova-video/adapter-config-prima-20261216.json`: tutti i valori `env.*.value` sono `***REDACTED***`.
- **Effetto**: un PUT con questo file romperebbe `ANTHROPIC_BASE_URL`, `CLAUDE_CODE_EXECUTABLE` e `CLAUDE_CONFIG_DIR`.
- **Correzione**: per il rollback usare le revisioni `4faaafdd-…` (VE) e `1f90e138-…` (MD) di `agent_config_revisions` (in `before_config` gli env sono integri), oppure un PATCH con le sole chiavi `{"model":"claude-opus-5-5","timeoutSec":10800}`.

### E9 · BASSA · Regole operative finite solo nel dettaglio, che nessuno legge
- **Dove**: `~/.paperclip/regole-comuni-dettaglio.md`. È identico al vecchio CLAUDE.md: `diff` dà solo la riga 1 diversa, quindi nessuna regola è persa del tutto. Queste però non sono più nel file caricato:
  - 124: «mai pubblicazioni «ora», di prova, anticipate o a mano su account veri»;
  - 107: «i messaggi del cliente vanno come commento su quel ticket; ricevuta di ogni dato nello stesso turno; `blocked` rifiutato non autorizza `done`»;
  - 97: «mai richiedere un dato che abbiamo già; segretarie: figlio a Boss con dati e fonte»;
  - 118: «account compromesso → fermati e avvisa Boss»;
  - 138: «exit diverso da 0 = errore, mai «finito»»;
  - sonde DB: «mai stampare colonne config, codici, chiavi, telefoni»;
  - riavvio server: «un timer temporaneo sparisce col riavvio: ricrealo come unità fissa».
- **Prova**: tra le run dalle 19:46 alle 21:30 c'è un solo accesso al dettaglio (run-log Sabrina `245812ae…ndjson`): `grep … ../../../../.paperclip/regole-comuni-dettaglio.md 2>/dev/null`, percorso relativo da una cwd sotto `/mnt/nvme2/projects/…` che non porta a `~/.paperclip` (non verificato in esecuzione). Inoltre `grep -n "regola N"` (CLAUDE.md:3) non trova le regole senza numero (BLOCCO, riavvio server, sonde).
- **Correzione**: in CLAUDE.md:3 sostituire con `grep -n -i "<parola chiave>" /home/mrxxx/.paperclip/regole-comuni-dettaglio.md` (percorso assoluto) e aggiungere tre righe:
  - `- 124: mai pubblicazioni «ora», di prova, anticipate o a mano su account veri.`
  - `- 107/97: messaggi del cliente come commento sul suo ticket, ricevuta di ogni dato nello stesso turno; mai richiedere un dato che abbiamo già.`
  - `- Exit diverso da 0 = errore, mai «finito». Account social compromesso → fermati e avvisa Boss. Sonde DB: mai stampare config, codici, chiavi, telefoni.`

### E10 · BASSA · Incoerenze tra agenti
- **ContentCreator** è su `claude-opus-5-5`, ruolo testi. Boss (`90652a02…`) l'ha portato opus→sonnet alle 11:46 e di nuovo sonnet→opus alle 12:00 (`agent_config_revisions`); costo 67,2 $ in 3 giorni. Boss può quindi cambiare modello agli altri agenti: rischio che riporti VE/MD su Opus (non verificato).
- **ContentExec**: il titolo è «Esecutore Haiku», ma `model=claude-opus-5-5` (62 run, ultima il 10/12). Correzione: `"model": "claude-haiku-5-5"`.
- **Opus con effort high**: RevisoreIT-Formale, RevisoreSQ, RevisoreSQ-XK (revisori, non video). Gli agenti video/immagine AvatarStudio, PhotoEditor e ArtDirector sono su Sonnet, YtEdit su Haiku: coerenti.
- **MD** ha `adapter_config.maxTurnsPerRun=300`: ignorato (`grep -c maxTurnsPerRun acpx-engine/execute.js` → 0). È solo rumore, si può togliere.
- **VE/MD** hanno `CLAUDE_CODE_PROMPT_CACHE_TTL=1h`, tutti gli altri `5m`. Con «un run = un contenuto» e un timeout di 45 min, la scrittura in cache a 1h, che costa di più, potrebbe non ripagarsi (non verificato, servono i dati di `cache_creation`).

### E11 · INFO · Contraddizioni già presenti prima del 16/12 (non introdotte oggi)
- VE AGENTS.md r.164-170 (regola 19: «programma il monitor `external_service`… `nextCheckAt`») contro r.56 (regola 138: «i monitor da soli non svegliano», si usa pk-lavoro) e contro CLAUDE.md:31 («vietati … Monitor, monitor a orario indovinato»). Correzione: togliere la sezione r.164-170 oppure ridurla a «usa pk-lavoro (regola 10)».
- `prova-video/analisi-run-video.md:46` propone «il tool Monitor», vietato da CLAUDE.md:31. È solo un documento, non un'istruzione.

## Non verificato
- Comportamento del timeout in esercizio: dopo le 20:38 non ci sono run video lunghe.
- Cosa riavvia un ticket lasciato `in_progress` senza job (E4).
- Quali hook di `~/.claude` scattano nelle run di Medico (E6).
- Greta: nessuna run dopo le 19:55.
