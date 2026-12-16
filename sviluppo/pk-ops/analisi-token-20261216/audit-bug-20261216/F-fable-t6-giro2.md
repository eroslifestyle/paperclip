FABLE: RESPINTO T6

# Verifica Fable T6, giro 2 · KRE-24731 · 16/12/2026 notte

Codice verificato: ramo gestionale, HEAD `61c3d449` (albero pulito). DB: `pk_registro` = 287 contenuti, 292 righe `contenuto_ticket`, 394 versioni, 1.562 file (uguale prima e dopo la verifica).
Metodo: sola lettura. `contenuti.giro(scrivi=False)` e `versioni.giro(scrivi=False)` su HEAD e sul commit `3734fe6b` (quello dei 620), query SELECT con `pq.sh`, due immagini aperte. Script: `/tmp/fable_t6/{dry,delta,trenta,recall,sim,vers,persi,own}.py`.

## Esito in breve

- Il calo 620 → 287 è corretto per circa 320 contenuti su 333: erano schermate caricate da Eros, foto ricevute dai clienti, ticket di servizio.
- T6 resta respinto per un altro motivo: il registro non vede i contenuti citati con percorso relativo, cioè quasi tutta la produzione di dicembre. Con la correzione i contenuti passano da 287 a 576.
- Sui 30 ticket dell'elenco: 22 conformi, 8 no.
- `contenuto_ticket.ticket_id` unico: sì (292 righe, 292 distinti, vincolo `contenuto_ticket_ticket_id_key`).
- Dry-run su HEAD = DB (287 / 292; 394 versioni, 59 contenuti con più versioni): il giro è ripetibile.

## 1. I 30 ticket dell'elenco

Atteso secondo 3.1, 3.2 e decisione del 16/12. «Prima» = commit dei 620.

| Ticket | Atteso | Ottenuto | Esito |
|---|---|---|---|
| KRE-3269 | no (foto ricevute dal cliente) | no | ok |
| KRE-3162 | sì, documento (8.5: analisi consegnata, html + md da run) | no | **no** (difetto 7) |
| KRE-5447 | versione v3/v4 del contenuto «copertina FB KeyOk» (radice KRE-5440, v2) | contenuto a sé, 2 versioni | **no** (D6); `foglio-confronto-*.png` finale (difetto 6) |
| KRE-9605 | no (1 allegato di Eros) | no | ok |
| KRE-3250 | sì, mp4 + copertina; foglio anteprime e foto cliente fuori | sì, 2 file finali | ok; v2 da riapertura senza file (vedi D5) |
| KRE-2642 | no | no | ok |
| KRE-2828 | sì | sì | ok; `anteprime-kre2828.png` finale (difetto 6) |
| KRE-15361 | no (ACCESSO) | no | ok |
| KRE-8094 | no (ACCESSO) | no | ok |
| KRE-19485 | no: ticket di programmazione, annullato, creato il 07/12 alle 16:07; il video lo cita KRE-19448 già tra le 15:31 e le 16:00 | sì, «scartato», con il video come finale | **no** (difetto 1) |
| KRE-1837 | sì | sì, 6 file | ok; `kre1837-foglio-anteprime.jpg` finale (difetto 6) |
| KRE-24541 | sì, con KRE-24548 dentro (ArtDirector ha prodotto il file) | sì, 1 ticket; KRE-24548 fuori | **no** (difetto 2) |
| KRE-13844 | no (schermate di sviluppo) | no | ok |
| KRE-1973 | no | no | ok |
| KRE-2436 | no: foglio di valutazione interno (immagine aperta) | sì | **no** (difetto 6) |
| KRE-2611 | no | no | ok |
| KRE-16348 | no | no | ok |
| KRE-404 | no | no | ok |
| KRE-1407 | sì | sì | ok; `anteprima-eros.png` finale (difetto 6) |
| KRE-2929 | sì, 2 versioni (pdf rifatto dopo riapertura) | sì, v1 + v2 riapertura, 2 file ciascuna | ok |
| KRE-1647 | no: `switch.png` è una schermata delle impostazioni YouTube (immagine aperta) | sì | **no** (difetto 6) |
| KRE-9725 | no | no | ok |
| KRE-1836 | sì | sì, 5 file | ok |
| KRE-8008 | no | no | ok |
| KRE-82 | no | no | ok |
| KRE-2680 | versione v4 del contenuto «NIPEC L1» (radice KRE-2662, v3) | contenuto a sé; v1 vuota + v2 «file» | **no** (D6, difetto 3) |
| KRE-12453 | no | no | ok |
| KRE-23390 | no ([TEST]) | no | ok |
| KRE-9685 | no | no | ok |
| KRE-7559 | sottoticket di KRE-7558 (è il montaggio, file in `consegne/KRE-7558/`) | fuori da ogni contenuto | **no** (difetto 2) |

Prove: `/tmp/fable_t6/trenta.py`; query sulle versioni di 2662, 2680, 2929, 3250, 5440, 5447 in `vers.py`.

## 2. Calo 620 → 287

333 persi, 0 nuovi, 287 comuni (`delta.py`). Membri 4.952 → 292: i 4.332 ticket non radice sono usciti per la decisione del 16/12 (figli senza file).

| Motivo | N | Giudizio |
|---|---|---|
| Solo allegati caricati da una persona (`originating_run_id` nullo): 534 file su 540 sono `image.png` | 244 | corretto (3.1.1b) |
| Solo percorsi citati che ora non sono più prova (file di un altro KRE, foto cliente) | 16 | corretto per 13; 3 veri persi: KRE-7559, KRE-7581, KRE-7568 (difetto 2) |
| Allegati da run con nome da schermata o anteprima | 40 | corretto (KRE-13844, KRE-9725, KRE-1438) |
| Percorsi di lavoro o ricevuti dal cliente (`/feedback/telegram/`, `provino`) | 14 | corretto (KRE-3269, KRE-1692, KRE-2373) |
| Titolo di servizio (ACCESSO, BLOCCO, Verifica, Collaudo) | 5 | corretto (KRE-8094, KRE-3972, KRE-10541) |
| Percorso assegnato a un altro ticket | 5 | il file resta nel registro; 2 produttori esclusi: KRE-24548, KRE-21687 (difetto 2) |
| Solo documenti allegati non PDF | 7 | 4 documenti veri persi: KRE-3162, KRE-1750, KRE-1778, KRE-3209 (difetto 7) |
| Seguito entrato in KRE-N / seguito di un non contenuto | 2 | corretto (KRE-4264 ora seguito di KRE-1704) |

Campione di 18 persi controllato sul DB (allegati da utente / da run): KRE-82 2/0, 1211 2/0, 1410 1/0, 2611 5/0, 2659 1/0, 3565 2/0, 4095 2/0, 8008 1/0, 9594 1/0, 9605 1/0, 9862 1/0, 10614 7/0, 11054 1/0, 12185 2/0, 20694 1/0, 1692 1/0 (più un provino): nessun file prodotto da un run. KRE-1438 0/5 e KRE-15616 4/3: i file da run sono schermate (`home-desktop.png`, `scelta-facebook-1280-light.png`).

Conclusione: il calo non è una perdita di contenuti veri, salvo 9 casi (difetti 2 e 7).

## 3. Difetti

### Bloccanti

**1. I percorsi relativi nei commenti non vengono letti (3.1.1d).**
`contenuti.py:12` (`PERCORSO_RE` accetta solo `/mnt/nvme2/projects/Progetti/…`), `:138-139` (filtro `like '%/mnt/nvme2/projects/Progetti/%'`), `:150-155`.
Prova: KRE-19448, KRE-23102 (6 reel) e KRE-23448 hanno 0 allegati e citano `contenuti/ErosDeGrande/video/completati/….mp4`, file che esistono: nessuno dei tre è in un contenuto. Misura (`recall.py`): 556 ticket citano un percorso relativo che esiste su disco con ruolo finale, 541 sono fuori da ogni contenuto; 459 file distinti assenti dal registro (205 mp4, 117 png, 62 pdf, 30 mp3, 130 md). Simulazione in sola lettura con le stesse regole (`sim.py`): 576 contenuti, 293 nuovi, di cui 263 creati a dicembre e 203 con media o PDF. Oggi il registro ha 45 contenuti di dicembre contro 112 di ottobre e 130 di novembre.
Effetto visibile nell'elenco: KRE-19485 tiene il video BI, che nella simulazione va al contenuto di KRE-19446 (richiesta del 07/12 15:30, padre di KRE-19448).
Correzione: riconoscere anche `contenuti/…` e `marketing/clienti/…` relativi, risolti sulla radice PragmaKreative; allargare il filtro SQL; stesse regole di esistenza, ruolo e confinamento.

**2. Chi ha prodotto il file resta fuori dal contenuto.**
`contenuti.py:151-153` (il percorso con il KRE di un altro ticket viene buttato), `:186-189` (un percorso a un solo ticket: gli altri perdono la prova), `:206-207` (senza prova il ticket esce).
Prova: 0 sottoticket su 292 righe. KRE-7559 (montaggio) fuori, KRE-7558 ha 1 ticket. KRE-24548 (ArtDirector, aperto 12:22:59, chiuso 12:23:56; file con mtime 12:23:44) fuori: il file va a KRE-24541, che lo presenta. Oggi 8 casi (`own.py`, `recall.py`); con il difetto 1 corretto il caso diventa normale (505 ticket per 459 file).
Correzione: separare proprietà del file (un solo contenuto) e prova di lavoro del ticket. Un ticket entra nel contenuto proprietario come `sottoticket` (o `seguito` se non è parente) quando la data del file cade nella sua finestra di lavoro, oppure quando il percorso porta il KRE della radice. Chi cita soltanto resta fuori. Il file non si duplica.

**3. Versioni aperte senza un file finale precedente (3.2).**
`versioni.py:41-43` e `:52-55`: nessun controllo «purché esista già un file finale o una consegna». Dichiarato corretto con D4, non lo è.
Prova: 15 versioni su 107 dalla seconda in poi non hanno alcun file finale prima del confine (10 «file», 5 «riapertura»); 13 contenuti hanno v1 senza file e v2 con tutti i file. KRE-2662: v1 04:35-06:17 vuota, v2 «file» 06:17 con i tre file `…-v3-…`. Uguale KRE-2680 e KRE-5440.
Correzione: un confine vale solo se esiste un file finale con `prodotto_at` precedente. Il «vN» nel nome del primo file non apre una versione.

**4. Stato «consegnato» senza prova (3.1.6): difetto 4 del primo verdetto, non corretto.**
`contenuti.py:268` passa `bool(classi.get(cid))`, sempre vero per una radice; `non_consegnato` e `bozza` (`:70-75`) non si raggiungono mai.
Prova: 277 consegnato, 6 in_lavorazione, 4 scartato; solo 18 dei 277 hanno un file da `registro_production` o da dichiarazione.
Correzione: `consegnato` solo con riga di `production-registro.jsonl` o dichiarazione; `done` senza prova = `non_consegnato`; aperto senza file finale = `bozza`.

### Da correggere nello stesso giro

**5. Riaperture di sistema nate da un commento ancora contate.**
`versioni.py:31` esclude solo `source='comment'`. Restano `deferred_comment_wake` (617 eventi) e `undelivered_comment_backstop` (1): 15 sui ticket dei contenuti. La regola 3.2c del contratto è il cambio di stato (`_previous.status = done` → `todo/in_progress/blocked`: 1.348 eventi). Correzione: togliere il ramo `reopenedFrom`, poi applicare la decisione su D5.

**6. Schermate e fogli di controllo ancora «finali».**
`contenuti.py:18` (i prefissi valgono solo a inizio nome), `:19` (`LARGHEZZA_RE` vuole `-` o `_` prima di `desktop`, `m390`).
Prova: 257 file finali in 119 contenuti hanno nome da anteprima o controllo; 20 contenuti esistono solo per quelli. Su 24 contenuti estratti a caso, 4 sono falsi (17%): KRE-8718 (`desktop-email.png` = pagina di accesso del gestionale, aperta), KRE-1838 (`p1.png` = schermata da telefono del gestionale, aperta), KRE-10235 (scheda del portale, aperta), KRE-14437 (`…-telefono-…-annotato.png`, stesso formato 780x1688). Più KRE-1647 e KRE-2436 dell'elenco. KRE-13753 invece è vero: `anteprima-1.png` è il foglio delle proposte di copertina (aperto).
Correzione in due classi. Schermate e controlli (`annotato`, `schermata`, `valutazione`, `confronto`, `prima-dopo`, `desktop-`, `mobile-`, `m390-` anche a inizio nome, `pN.png`): mai finali, mai prova di contenuto. Fogli che mostrano un lavoro vero (`anteprim`, `contact-sheet`, `fotogramm`, `foglio-`, cercati ovunque nel nome): fuori dai finali quando il contenuto ha altri finali; se sono l'unica prova restano, perché il lavoro esiste (KRE-13753).

**7. Documenti allegati non PDF tutti esclusi (8.5).**
`contenuti.py:172`. Persi: KRE-3162 (analisi html), KRE-1750 (piano editoriale html), KRE-1778 (strategia md), KRE-3209 (calendario xlsx per NIPEC).
Correzione: finali anche `.html`, `.md`, `.docx`, `.xlsx`, `.pptx` allegati da un run; esclusi `.json`, `.txt`, `.log`, `.csv` e i nomi `rapporto-lotto`, `elenco-`, `log-`.

**8. Metadati degli allegati non letti: difetto 5 del primo verdetto, parziale.**
`contenuti.py:278-281`. 1.395 file su 1.562 hanno `metadati_stato = non_letti`, durata e larghezza a 0; `percorso_locale` contiene l'object_key, non un percorso. I file ci sono: `~/.paperclip/instances/default/data/storage/<object_key>` (letti `conf.png` 59.938 byte e `valutazione-kre2436.png`).
Correzione: `percorso_locale` = percorso assoluto nello storage; `file_meta.leggi` con la cache già scritta per D9.

**9. File doppi.** 38 gruppi con lo stesso sha256 nello stesso contenuto (76 righe); 32 sha presenti in più contenuti. Correzione: un solo file per sha dentro il contenuto; i sha in più contenuti si chiudono con D6.

### Correzioni dichiarate e confermate

D1 (`contenuti.py:20`, RICHIESTA non è più servizio), D2 (116 file `registro_production` su 116 con `prodotto_at`), D8 (KRE-4264 seguito di KRE-1704; 5 seguiti), D9 (`:254-257`), D12, D14 (`:55-63`), D17 (lock `:250-253`), D18 (`:151`, `/provino`), D19 (`registro-contenuti.py:34-35`). Primo verdetto: difetto 2 risolto (0 file senza run), difetto 7 risolto (contenuto più grande: 3 ticket).
D3 parziale: stato corretto sull'ultima versione; `consegnata_at` delle versioni intermedie è l'inizio della successiva. D4 a metà: v1 dal primo run sì, controllo del file precedente no (difetto 3). D7 a metà (difetti 6 e 7).
Versioni 3.2a (dichiarazione) e 3.2b (richiesta): accetto il rinvio a T8 e T11, perché prima non esistono né dichiarazioni né la tabella `richiesta`. Diventano criterio di accettazione di T8 e T11.

## 4. Difetti rimandati: nessuno blocca T6

| Difetto | Tocca | Da chiudere prima di |
|---|---|---|
| D10 un solo cambio per tutti i giorni | `costi.py` (T3) | T10 (import in produzione) |
| D11 alias non risolti senza segnalazione | `costi.py` (T3) | T16 |
| D13 test costi che non prova il codice vero | `test_costi.py` (T3) | T10 |
| D15 filtro azienda e cursore | `strumenti.py` (T5) | T9 |
| D16 eccezione muta, semaforo per processo, `.m4v` | `file_meta.py` (T6) | insieme al difetto 8: il lock D17 impedisce già due giri insieme, quindi il limite di 2 processi regge |
| D20 energia nulla | parametri (T5) | T9 |
| D21 doppio conteggio in `usageByModel` | `raccolta_run.py` (T2) | T9 |

D21 chiuso con prova: non è cumulativo in generale (456 coppie di run consecutivi della stessa sessione a dicembre: l'output non cala nel 54,6% dei casi, come per valori indipendenti). Il caso reale riguarda i soli 2 run con più modelli nel registro (179d0f3c, 32774581): la voce haiku identica è contata due volte, 81.886 token in ingresso e 0,043 USD. Correzione in T2: per le sessioni riprese con più modelli sottrarre la voce del run precedente.

## 5. Raccomandazioni per Eros

### D5 · riaperture da commento

Dati: 2.747 eventi `reopenedFrom = done`: 2.127 da commento della board, 618 di sistema nati da un commento. Sui 292 ticket dei contenuti: 71 da commento della board su 26 contenuti; 38 (54%) sono seguiti da un file finale nuovo, 33 no. Con le regole attuali 35 versioni su 107 dalla seconda in poi non hanno alcun file (32 sono riaperture; KRE-3250 v2 dura 2 minuti).

Raccomandazione: né tutte né nessuna. Una riapertura, da commento o da cambio di stato, apre una versione solo se prima della chiusura successiva nasce un file finale nuovo. Il confine è il momento del commento, così il lavoro della revisione va alla revisione e non alla versione prima. Senza file nuovo è una domanda o un'approvazione: nessuna versione, i run restano alla versione precedente.
Motivi: è la definizione del contratto (sezione 4: modifica = seguita da un file nuovo; approvazione = senza file nuovo); i commenti sono di Eros, quindi revisione interna contata a parte (risposta 7); escluderle tutte perde 38 revisioni vere, contarle tutte ne aggiunge 33 finte.
Tocca la regola 3.2c: serve il sì di Eros.

### D6 · figlio con file proprio sotto un padre contenuto

Dati: 37 radici hanno un padre contenuto; solo 8 condividono un file con lo stesso nome logico del padre (KRE-15261 «CORREZIONE» della landing, KRE-22476 «rifare la copertina»). Le altre 29 sono lavori diversi: sotto KRE-1647 stanno copertina Facebook (KRE-1650), kit immagini (KRE-1654), mascotte 3D (KRE-1662). In più 22 padri non contenuto hanno 71 figli radice, e in 5 gruppi i fratelli rifanno lo stesso file: KRE-2662/2680 (NIPEC L1 v3 e v4), KRE-5440/5447 (copertina v2, v3, v4), KRE-7558/7564.

Raccomandazione: no alla proposta così com'è (ogni figlio con file = nuova versione del padre): fonderebbe 29 lavori diversi su 37. Sì alla regola stretta:
- stesso file logico (stesso percorso, oppure stesso nome tolto `vN`, esclusi i nomi generici e i fogli di controllo) di un contenuto del padre **o di un fratello**: il ticket entra in quel contenuto come sottoticket e apre una versione; radice = il ticket più vecchio;
- file diverso: resta un contenuto a sé, come dice 3.1.4 («se stesso compreso»);
- `versione=nuovo` nella dichiarazione vince sempre.
Così le revisioni fatte in un ticket nuovo hanno il loro costo (9.4) e i contenuti non si gonfiano. Chiude anche i 32 sha presenti in più contenuti.

## 6. Per ripresentare T6

1. Correggere i difetti 1-9; applicare D5 e D6 secondo la decisione di Eros.
2. Rifare le tabelle e scrivere «PRONTO PER FABLE: T6».
3. Elenco di prova di Fable per il giro 3 (atteso tra parentesi):
   - contenuto sì (radice nella simulazione): KRE-23102 (6 reel), KRE-23448, KRE-24443, KRE-24513, KRE-24624, KRE-20371, KRE-22170, KRE-24708;
   - video BI `edg-video-bi-eros-9x16.mp4`: un solo contenuto, con KRE-19448 dentro e senza KRE-19485;
   - documenti sì: KRE-3162, KRE-1750, KRE-3209;
   - revisioni come versioni: KRE-2680 in KRE-2662, KRE-5447 in KRE-5440, KRE-15261 in KRE-15100, KRE-22476 in KRE-22388;
   - produttore dentro: KRE-7559 in KRE-7558, KRE-24548 in KRE-24541, KRE-21687;
   - contenuto no: KRE-19485, KRE-1647, KRE-2436, KRE-8718, KRE-14437, KRE-1838, KRE-8008, KRE-13844, KRE-23390, KRE-3269, KRE-24626 (cita il file di KRE-24624);
   - versioni: KRE-2929 (2, entrambe con file), KRE-2662 (nessuna v1 vuota), KRE-3250 (secondo D5).
