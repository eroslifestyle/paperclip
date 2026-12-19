# Esperimento istruzioni-corte-v1

Piano: `~/.claude/plans/crystalline-wandering-toucan.md` (Ondata 3 dell'auto-ottimizzazione, scelte di Eros del 19/12/2026).

## Cosa contiene
- `gruppi.json`: agenti in PROVA (WebDeveloper, ArtDirector, MotionDesigner, ContentCreator) e di CONFRONTO (Boss, VideoEditor, AutomationEngineer). Lo legge anche `misura-sprechi/ottimo.py` per la misura per gruppo.
- `blocchi/01-blocco-comune/`: `originale-1.md` (testo esatto del blocco comune di chiusura, ~8.200 caratteri, non modificare) e `corto.md` (~2.000 caratteri: regole di ogni run + rimando al dettaglio). I blocchi piccoli sono stati esclusi: il rimando li avrebbe allungati.
- `file-comune/`: `originale.md` (copia esatta di `~/.paperclip/CLAUDE.md` al 19/12, non modificare) e `corto.md` (−35%).
- `controllo-regole.py`: rapporto sulle coppie originale/corto (marcatori, rimando, gettoni spostati nel dettaglio). Esce «NON OK» per scelta: conta come mancanti i dettagli spostati di proposito nel file di dettaglio e ha tetti di lunghezza più stretti di quelli accettati. I testi sono stati riletti a mano il 19/12: ogni sezione dell'originale ha il suo riassunto, i divieti assoluti e le regole di sicurezza restano per esteso.

## Come funziona (rimando ai dettagli)
- Il comando leobox `medico_istruzioni_esperimento` (`automazioni-n8n/leobox/medico_esperimenti.py`) per ogni agente in prova scrive `AGENTS.md.prossima` + `.applica-subito`: la coda ufficiale (`applica-istruzioni-in-coda.py`, timer ogni 10 min) la applica dall'API Paperclip con revisione e copia `AGENTS.md.prima-coda-<data>`.
- Il testo completo resta leggibile: il comando copia la variante originale in `dettagli-comuni/01-blocco-comune.md` accanto all'`AGENTS.md`, e l'originale del file comune in `~/.paperclip/CLAUDE.dettagli.md`.
- I 4 agenti in prova entrano nelle esenzioni a tempo di `marketing/libreria/istruzioni-comuni/prove-in-corso.json`, così `blocco-comune.py --test` non dà allarme.
- Il flow n8n `medico-esperimenti` guida le fasi (48 ore di sola misura, 3 giorni accesa, confronto, freno) e scrive la riga nel riepilogo delle 8.

## Come si torna indietro
- Normale: azione `ritira` del comando (la chiama il flow). La prima chiamata rimette il testo originale in coda; quella del giorno dopo cancella i file di dettaglio e le esenzioni.
- A mano, in emergenza:
  - agenti: ripristinare dall'API Paperclip la revisione precedente oppure scrivere in `AGENTS.md.prossima` il contenuto di `AGENTS.md.prima-coda-<data>` più recente prima dell'esperimento e creare `.applica-subito`;
  - file comune: copiare `~/.paperclip/CLAUDE.md.prima-esperimento-istruzioni-corte-v1` su `~/.paperclip/CLAUDE.md`;
  - poi togliere `dettagli-comuni/`, `~/.paperclip/CLAUDE.dettagli.md` e le voci dei 4 agenti in `prove-in-corso.json`.
