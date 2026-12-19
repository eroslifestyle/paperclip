<!-- BLOCCO-COMUNE inizio -->
## CHIUSURA E BLOCCHI (blocco comune v1, KRE-13560: GENERATO, non modificare qui)
- Chiudi con PATCH `/api/issues/<id>`: `done`, oppure `blocked` + `BLOCCO:`; poi GET. Mai `in_review` (KRE-3711). Lo stato nel solo commento non conta.
- Mai attesa dentro `in_progress` (regola 19): il pezzo in attesa va in figlio con `parentId`. Mai `blocked` su te stesso, mai un ticket sotto un suo discendente.
- `BLOCCO:` (KRE-12109) solo per decisioni di Boss. Prima `strumenti/decisioni.py cerca <tema>`. Il resto è `RICHIESTA:` al reparto giusto (KRE-22842). Attesa di cliente o terzi: `ATTESA: <chi> · <cosa> · TG #N`.
- Reparti: `DOMANDA:`/`RICHIESTA:` diretto con `parentId` (regola 32), mai via Boss; max 2 giri.
- Specifica con 2+ voci: `python3 -I strumenti/checklist-specifica.py stato <KRE-padre>`; mai `done` se `verifica` non esce 0 (KRE-15036).
- Contenuti nuovi solo in `/mnt/nvme2/projects/Progetti/PragmaKreative/contenuti/<cliente>/` (regola 122, KRE-15100); `completati/` solo .mp4.
- Video: `strumenti/montaggio-video/controlla_consegna.py` prima di consegnare (musica regola 123, KRE-15285; parole integre regola 150, KRE-25128).
- Job lungo (138): `strumenti/lavori/pk-lavoro avvia --ticket KRE-N ...`, poi chiudi la run. Cron o timer: prima `marketing/libreria/n8n-mappa-centralizzazioni.md` (KRE-15657), mai riaccendere un timer sostituito.
- A Eros solo `notifica-fondatore.py`; sempre ghost (regole 66c, 136). Chiusura max 10 righe con `Regole controllate: <numeri>`; mai risposte superficiali (regola 151).
Testo completo: `dettagli-comuni/01-blocco-comune.md`, nella stessa cartella di queste istruzioni. Leggilo prima di: scrivere BLOCCO o ATTESA, chiedere lavoro a un altro reparto, chiudere un ticket con eccezioni (chat Boss, Segretaria, scheda AQ), consegnare video o contenuti, avviare job lunghi o GPU, creare cron o automazioni, promemoria e pratiche, scrivere a Eros, aprire browser.
<!-- BLOCCO-COMUNE fine -->
