# Audit D · registro contenuti KRE-24731 (T1-T6) · 16/12/2026

**SHA analizzato: `1afa08083c49e1838bd8a3a10468301362136fe5`** (HEAD del ramo gestionale al momento dell'analisi).
Durante l'audit HEAD è passato da `cfffdfc3` a `1afa0808`: WebDeveloper ha aggiunto 4 righe in `contenuti.py` (167-182, figli solo con file). Le righe `contenuti.py:1-166` sono uguali nei due commit; `versioni.py`, `file_meta.py`, `costi.py`, `raccolta_run.py`, `strumenti.py` e `ponte_canone.py` non sono cambiati.
Metodo: lettura del codice; `contenuti.giro(scrivi=False)` e `versioni.giro(scrivi=False)` eseguiti con connessione `readonly` (script in `/tmp/audit_d/dry*.py`); query solo SELECT con `pq.sh`. Lo stato del DB `pk_registro` viene dal giro delle 21:24-21:27, cioè dal codice di 28682746/cfffdfc3: per contenuto_ticket fa fede il dry-run.

## Test eseguiti

| Prova | Esito |
|---|---|
| `py_compile`/`ast.parse` di tutti i file | ok (11 file) |
| `ponte_canone.py` contro `ponte-consumi-paperclip.py` prima di fc308e96 (confronto AST) | `ABBONAMENTI`, `PRIMO_GIORNO`, `CAMBIO_USD_IN_EUR`, `piu_mesi`, `periodo_pagato`, `quote_canone`: **identici** |
| `quote_canone` con token sintetici su 70 giorni | contato = ripartito + futuro per ogni periodo, ad esempio giorgio 21/11-21/12: 219,6 = 184,8673 + 34,7327 |
| `file_meta.leggi` su un file vero (`keyok-servizi-45s.mp4`) | sha256 uguale a hashlib sul file intero, durata 45,0 e 1080x1920, 0,15 s |
| `test_costi.py` | **NON eseguito**: fa INSERT e UPDATE su `pk_registro` (con rollback alla fine), quindi tiene lock sulle righe mentre WebDeveloper lavora. Il brief chiede solo SELECT |
| Ricalcolo dei costi nel DB | 0 righe su 61.097 con `costo_listino_usd` o `eur` diverso da token x prezzi x cambio |

## Difetti di Fable 1-8, stato all'HEAD

| # | Stato | Dove | Prova |
|---|---|---|---|
| F1 versioni 3.2 assenti | **parziale** | `versioni.py` (nuovo) | Ci sono (c) riapertura, (d) seguito, (e) file v2/sha. Mancano (a) e (b), rimandati a T8/T9 (`versioni.py:1-2`). Il giro (dry-run) dà 388 versioni: 255 iniziali, 74 riapertura, 56 file, 3 seguito. Restano i bug D2-D5 e il modulo non è chiamato da `registro-contenuti.py` (D19) |
| F2 allegati utente = finali | **risolto** | `contenuti.py:98-99` | `select ... where ia.originating_run_id is null` → 0 file nel registro. Sorgente: 701 asset da utente senza run, 1939 da agente con run |
| F3 percorso citato = file prodotto | **parziale** | `contenuti.py:119-125` | Filtri aggiunti: file esistente, sotto le radici, senza altri KRE nel percorso. Restano 33 file da commento, tra cui casi sbagliati (D18) |
| F4 stato sempre «consegnato» | **no** | `contenuti.py:59-64`, `:215` | `ha_finale = bool(classi.get(cid))` è sempre vero per un contenuto, quindi `non_consegnato` e `bozza` non si raggiungono mai. Dry-run: consegnato 246, in_lavorazione 5, scartato 4. 228 dei 246 «consegnato» non hanno prova di consegna (nessun registro_production né dichiarazione) |
| F5 metadati allegati non letti | **parziale** | `contenuti.py:226-228` | Da `assets` arrivano sha, byte e mime (1342/1342), ma `durata_s` e `larghezza_px` sono 0/1342 e `metadati_stato='non_letti'`. I file sono su disco: `~/.paperclip/instances/default/data/storage/<object_key>` (verificato con find). In più `percorso_locale` contiene l'object_key relativo, non un percorso locale (`:225`) |
| F6 file doppi allegato+registro | **parziale** | `contenuti.py:147-159` | Il dedupe vale solo per percorso tra file non allegati. Stesso sha tra allegato e file locale nello stesso contenuto: 7 casi. Stesso sha ripetuto nello stesso contenuto: 36 gruppi, 72 righe |
| F7 KRE-1170 con 546 ticket | **risolto (misura)** | `contenuti.py:25-26`, `:171-181` | Il contenuto più grande ha 3 ticket (KRE-2138). Ci si arriva però con effetti collaterali: D1, D6, 0 sottoticket |
| F8 minori | **parziale** | vari | `and False`: rimosso. Ricorsione: protetta da `visti` e `MAX_SALITA`. `registro-contenuti.py:8` importa solo `raccolta_run, costi`: no (D19). `do nothing` (`:232`): resta, ma il giro cancella prima le righe; scarta in silenzio solo i doppi dentro lo stesso giro. Work product: ramo morto, perché `issue_work_products.url` è NULL su 1961/1961 righe (sono copie degli allegati, `metadata.attachmentId`). La docstring cita `proponi`, che non esiste (`:3`) |

## Bug nuovi

### D1 · ALTA · i ticket «RICHIESTA:» con file prodotti sono esclusi
`contenuti.py:20` (`SERVIZIO_RE` comprende `RICHIESTA`), `:160-161`, `:171` @1afa0808.
Prova (dry-run): 49 ticket hanno file classificati ma restano fuori da ogni contenuto, tutti per titolo «servizio». Di questi, 44 sono `RICHIESTA:`, con **191 file finali persi**. Esempio: KRE-2767 «RICHIESTA: 3 video nuovi KeyOk», done, 0 figli, allegati da run `KO-NEW-2759-0{1,2,3}-720p.mp4`. Altri: KRE-2766 (26 statici), KRE-2726. Il prefisso senza confine di parola prende anche titoli come «Accesso…» e «Blocco…».
Correzione: togliere `RICHIESTA` da `SERVIZIO_RE`, perché la richiesta del cliente è il contenuto. Ancorare i prefissi (`BLOCCO:` e `ACCESSO ` con `\b`) e usare l'elenco «supporto» della decisione 16/12 solo per blocchi, timer, controlli e ticket tecnici.

### D2 · ALTA · versioni «file» datate all'ora del giro
`versioni.py:31` (`coalesce(prodotto_at, creato_il)`), `:37`, `:43`; `contenuti.py:109` (registro_production con `ts=None`).
Prova: 120/120 file registro_production hanno `prodotto_at` NULL. Due versioni `origine='file'` hanno `inizio_at = 2026-12-16 21:27:29.266532+01`, cioè il `creato_il` delle righe file reinserite dal giro. Poiché `contenuti.giro` cancella e reinserisce i file a ogni passaggio, il confine si sposta a ogni giro e il risultato non è idempotente. Gli stessi file finiscono sempre nell'ultima versione.
Correzione: per registro_production prendere la data dalla riga jsonl (o la mtime del file). Se manca la data, il file non apre una versione e va alla v1 (oppure resta senza versione con una segnalazione). Mai usare `creato_il`.

### D3 · MEDIA · tutte le versioni risultano «consegnata»
`versioni.py:60-62`.
Prova: versioni «consegnata» anche su contenuti in_lavorazione (22) e scartati (5). 9 versioni «consegnata» hanno `consegnata_at` NULL. Per le versioni non ultime, `consegnata_at` è l'inizio della versione dopo, non una consegna.
Correzione: lo stato si ricava dallo stato del contenuto e dalla prova di consegna della versione. L'ultima versione aperta è `bozza`. `consegnata_at` va valorizzato solo con una prova (file finale prodotto o chiusura).

### D4 · MEDIA · v1 e condizione «file finale già esistente» non seguono il 3.2
`versioni.py:15` (v1 = `issues.created_at`), `:47-51`.
Prova: in 55 casi su 255 il primo run di lavoro arriva più di un'ora dopo l'inizio della v1. 7 versioni da riapertura non hanno alcun file finale prima del confine, mentre il 3.2 vuole un file finale o una consegna.
Correzione: v1 parte da `min(run.inizio_at where di_lavoro)`. Un confine vale solo se esiste già un file finale con data precedente.

### D5 · MEDIA · le riaperture contate sono il triplo di quelle del contratto
`versioni.py:25-26`.
Prova: la condizione del codice dà 3.970 eventi su 1.880 ticket. Il formato `changes.status` usato nel contratto dà 1.347 eventi su 911 ticket. La differenza viene da `reopenedFrom='done'` con `source='comment'`: 2.623 righe senza `changes`.
Correzione: decidere (Fable/Eros) se una riapertura per commento è una revisione. Se no, filtrare `source<>'comment'` o richiedere `changes.status`. Che ogni riapertura da commento sia una revisione non è verificato.

### D6 · MEDIA · i figli con file propri diventano contenuti separati, i sottoticket spariscono
`contenuti.py:169-170` (con_finale prima della salita), `:175-176`.
Prova (dry-run su HEAD): relazioni = radice 255, seguito 4, **sottoticket 0**. 35 radici hanno il padre che è a sua volta un contenuto (KRE-1652, 1654, 1650, 1662, 1663, 1655 sotto KRE-1647; KRE-1633 e KRE-1641 sotto KRE-1558, …). La decisione del 16/12 dice che un figlio entra nel contenuto se ha prodotto un file o una versione. Oggi invece ogni figlio con un file diventa un contenuto a sé, e token e tempi del padre non vengono sommati.
Correzione: serve una decisione di Fable. Se il padre è un contenuto, il figlio con file finale entra come `sottoticket`/versione, salvo dichiarazione «versione=nuovo».

### D7 · MEDIA · tra i «finali» ci sono allegati tecnici e di controllo
`contenuti.py:141-142`: un allegato da run è `finale` se non è `scartato`.
Prova: 45 allegati finali .md/.html/.txt/.log/.json (`rapporto-lotto-37.md`, `piano-da-approvare.html`, `elenco-video-rifatti.md`). Diventano contenuti anche ticket di analisi, come KRE-3162 «Analisi approfondita gestionale CRM». 277 file finali in 125 contenuti hanno nomi da anteprima o controllo (`anteprim|contact-sheet|fotogramm|frame|griglia|confronto|mosaico`). L'elenco non è verificato file per file: `griglia-2x3` può essere un prodotto vero.
Correzione: per gli allegati, `finale` solo per le famiglie video, immagine, audio e pdf. Aggiungere a `LAVORO_PREFISSI` `foglio-anteprime`, `contact-sheet` e `fotogrammi`. Per i documenti serve una dichiarazione.

### D8 · MEDIA · un seguito con file propri diventa radice invece di entrare in KRE-N
`contenuti.py:169-170`: il controllo con_finale viene prima di `:178`.
Prova: KRE-4264 («Seguito di …» con KRE-N in un contenuto) è radice. Il 3.1.5 vuole che entri come `seguito`. Oggi c'è 1 caso, ma il comportamento è sbagliato.
Correzione: controllare il seguito prima di `con_finale`, a meno di una dichiarazione `versione=nuovo`.

### D9 · MEDIA · il giro rilegge e ricalcola lo sha di tutti i file ogni volta
`contenuti.py:207` (delete), `:226` (`file_meta.leggi`).
Prova: 153 file locali, 728 MB, di cui 120 su `/mnt/backup/archivio/...`, il disco SMR che va in standby. Con il timer T12 ogni 5 minuti il disco si sveglia e 728 MB vengono letti a ogni giro.
Correzione: non cancellare le righe file. Upsert e cache dei metadati con chiave (percorso, mtime, size); `file_meta.leggi` solo se cambiano.

### D10 · MEDIA · un solo cambio, applicato anche ai giorni precedenti
`costi.py:36`, `:74-81`.
Prova: `pk_registro.cambio` ha una sola riga (2026-11-26, 0,911162). 33.120 righe su 61.097 hanno `cambio_giorno` successivo al giorno del run. Il 7.4 chiede `cambio_giornaliero` del gestionale per giorno.
Correzione: semina giornaliera da `cambio_giornaliero` (API del gestionale), come da contratto.

### D11 · BASSA · alias non risolti senza segnalazione
`costi.py:71`.
Prova: 4.036 righe non locali restano con `listino_data` NULL: sconosciuto 3.435, gemini-4-hydrogen-medium 538, chatweb 61, anthropic/unknown 1. Non c'è nessuna segnalazione (3.8 «Alias non risolto → … e segnalazione»).
Correzione: scrivere una segnalazione o un contatore per ogni modello non risolto, e dichiarare costo 0 e provider non-Anthropic dove ha senso.

### D12 · BASSA · il giorno del run dipende dal fuso della sessione
`costi.py:53` (il commento dice UTC), `:58` (`::date`).
Prova: `show timezone` = Europe/Rome, quindi oggi vale l'ora di Roma. Con `PGTZ=UTC`, 2.671 run cambierebbero giorno, e quindi listino e cambio.
Correzione: `(coalesce(r.inizio_at, r.creato_at) at time zone 'Europe/Rome')::date` e commento corretto.

### D13 · BASSA · il test costi non prova il codice di produzione
`costi.py:57`, `:107` (hack `replace` sulla stringa SQL); `test_costi.py:20`, `:24`, `:36`.
Prova: il test esegue `CALCOLA` grezzo, mentre `applica` esegue la versione dopo `replace`. Il test scrive nel DB vero (INSERT su listino e UPDATE, con rollback) e fallisce se ci sono righe nuove ancora da calcolare. Non controlla EUR, cambio e arrotondamento.
Correzione: togliere la colonna fittizia da `CALCOLA`, mettere il test su uno schema temporaneo o un DB di prova, aggiungere controlli su EUR e cambio.

### D14 · BASSA · percorsi dichiarati non confinati (CWE-22)
`contenuti.py:117` (`"…/PragmaKreative/" + p` senza normalizzazione), `:107-109`; `file_meta.leggi`.
Prova: 1.059 percorsi dichiarati o di registro fuori da `/mnt/nvme2/projects/Progetti/PragmaKreative/`, per esempio `/mnt/backup/archivio/...`, quindi leciti. Però `file=../../..` o qualunque percorso assoluto viene letto e passato a sha256 e ffprobe.
Correzione: `realpath` + `commonpath` su un elenco di radici consentite (PragmaKreative e archivio); rifiutare `..`.

### D15 · BASSA · strumenti
`strumenti.py:132`: `select issue_number, id from issues` senza `company_id`. Ci sono 2 company e i numeri 1 e 2 sono doppi, quindi la mappa si sbaglia.
`strumenti.py:137`: `da_ts = max(inizio_at) - 1 giorno` salta i lavori pk-lavoro iniziati prima e chiusi dopo. Non verificato con un caso reale.
`strumenti.py:69`: la ricerca delle attese scorre tutto il dizionario per ogni lavoro (O(n·m)).
Correzione: filtro company; cursore su `finito_il`; dizionario indicizzato per (nome, ts).

### D16 · BASSA · file_meta
`file_meta.py:52`: `except Exception` senza log. `:9`: il semaforo vale dentro un solo processo, quindi due giri contemporanei fanno 4 letture. `.m4v` e `.stl` → famiglia «documento».
Correzione: loggare l'eccezione; usare un `flock` su un file per il limite tra processi.

### D17 · BASSA · transazioni, concorrenza, marcatura stima
`contenuti.py:195`, `:203` e `versioni.py`: le connessioni non vengono mai chiuse. Nessun lock tra giri contemporanei: delete e reinsert in parallelo possono andare in deadlock o violare l'indice unico.
`contenuti.py:212`: `stima=true` con «storico» fisso anche dopo l'avvio. Il parametro `data_avvio_registro` non esiste in `pk_registro.parametro` (0 righe di parametri).
Correzione: `pg_advisory_lock` all'inizio del giro, `try/finally close`, stima legata a `data_avvio_registro`.

### D18 · BASSA · percorsi nei commenti attribuiti male
`contenuti.py:121`: `KRE-\d+` distingue le maiuscole, quindi KRE-13753 prende `…/scatti/kre13901-computer.png`. `LAVORO_PARTI` non comprende `provino`: KRE-1692 prende `provino/A/provino-A.mp4` come finale.
Correzione: `re.I` e `kre-?\d+`; aggiungere `/provino` ai percorsi di lavoro.

### D19 · BASSA · il giro unico non chiama contenuti e versioni
`registro-contenuti.py:8`, `:253-256`. L'ordine contenuti → versioni non è garantito, e tra un giro e l'altro `file.versione_id` resta NULL (cancellato con i file).
Correzione: chiamare in sequenza `contenuti.giro()` e `versioni.giro()` dentro lo stesso lock.

### D20 · BASSA · energia sempre NULL
`strumenti.py:51-54`. `pk_registro.parametro` non ha righe per `gpu_potenza_media_w` ed `energia_eur_kwh`. La decisione 5 di Eros (0,25 €/kWh STIMA, watt dai sensori) non è applicata.

### D21 · INFO · possibile doppio conteggio nella sorgente
`raccolta_run.py:45-71` copia `usageByModel` così com'è. I run 179d0f3c e 32774581 sono della stessa sessione 78108bfd e hanno la voce haiku identica (81.886 in / 7.338 out). Se Paperclip cumula i valori per sessione, è un doppio conteggio. Non verificato.

### Nota T4
`ponte_canone.py` è identico al codice spostato (confronto AST), ma il registro non lo importa ancora: il costo reale non viene calcolato in `pk_registro`. Il 3.8 dice «usato da entrambi».

## Non verificato
- D5: se ogni riapertura da commento sia una revisione.
- D7: i 277 nomi da anteprima non sono stati controllati uno per uno.
- D15: il caso reale di un lavoro pk-lavoro perso.
- D21: se `usageByModel` sia cumulativo.
- `test_costi.py`: non eseguito.

Query e script: `/tmp/audit_d/dry.py`, `dry2.py`, `dry3.py` (sola lettura).
