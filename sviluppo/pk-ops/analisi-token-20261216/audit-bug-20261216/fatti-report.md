# Fatti verificati per il report — audit bug Paperclip 16/12/2026 notte

## Verdetto
42 bug nelle aree A (13), B (13), C (6) ed E (10), più 8 minori C7-C14 e i difetti del registro KRE-24731 (area D). Corretti tutti quelli certi tranne le scelte che restano a Eros. Scoperta principale: le query dei costi usavano il listino Opus 4 (15/75 $/M) invece del 5.5 (4/20): i costi erano gonfiati di circa 3 volte. Il «77 $/h» del 16/12 è in realtà 20-22 $/h; 07-09/12 era 9-13 $/h, non 20-30.

## Costi corretti (listino 5.5 e costUsd della CLI), $/h
| giorno | vecchia query | listino 5.5 | CLI costUsd |
| 07/12 | 31,9 | 12,5 | 12,7 |
| 08/12 | 22,2 | 9,1 | 9,2 |
| 09/12 | 19,4 | 6,2 | 9,5 |
| 10/12 | 50,4 | 14,3 | 15,0 |
| 11/12 | 49,9 | 14,4 | 14,8 |
| 12/12 | 68,4 | 23,5 | 24,6 |
| 13/12 | 103,6 | 31,5 | 37,5 |
| 16/12 15:18-19:55 | 77,1 | 19,6 | 22,4 |
| 16/12 19:55-21:35 | 57,6 | 15,8 | 20,6 |
Regressione su 13.180 run contro costUsd: Opus cache scritta 7,72 $/M, letta 0,185, output 24,7 (R2 0,895) → conferma listino 5.5, non 15/75.

## Bug per area (gravità · stato)
A — patch filtro e avvio leggero (dist Paperclip)
- A1 critico: ogni risveglio scartato fa ripartire un retry del core (verificato: 14 run scartati → retry riusciti, 2,2 M token dalle 19:55; 15 transient_failure_retry, 8 recovery_action_restored, 2 assignment_recovery, 1 continuation). Mitigato: tolti issue_disposition_repair e issue_execution_promoted dal filtro. Causa nel core non isolata. Gli scarti per blocco fermo (261) non generano retry.
- A2 alto risvegli chiesti da utente scartati · corretto
- A3 alto promoted perde la reason originale · mitigato via config
- A4 alto commenti umani durante il run ignorati · corretto
- A5 medio regex «nessuna azione» non ancorata (292 falsi in 3 gg) · corretto
- A6 medio monitor e risvegli scartati senza scadenza · corretto (6 h)
- A7 medio run cancellato dal filtro preso come ultimo run · corretto
- A8 medio regola Attesa annulla Passo (solleciti e DIFETTO BLOCCANTE scartati) · corretto
- A9 basso righe doppie nel log (101 su 310) · corretto
- A10 basso PK_AVVIO_LEGGERO_MESSAGGI ignorato · corretto
- A11 medio storico ridotto ma prompt dice «completo» · corretto
- A12 basso patch non registrate nel verificatore · corretto (08 rigenerata, 09 nuova)
- A13 basso log senza rotazione · corretto (50 MB)
B — strumenti
- B1 alto controllo 08:20: 181 casi quasi tutti falsi (99 su ticket done) · corretto → 7 casi
- B2 alto ticket duplicati · corretto (un ticket al giorno, commento su quello aperto)
- B3 medio ticket del controllo controlla se stesso · corretto
- B4 medio API limitata a 1000 · corretto (query DB)
- B5 basso stato scheduled_retry · corretto
- B6 alto sentinella: errore DB silenzioso · corretto (problema «alta» db_irraggiungibile)
- B7 alto avviso Telegram oltre 6 righe rifiutato (15/12) e segnato come inviato · corretto
- B8 alto riavvio Paperclip anche se la patch fallisce · corretto (solo patch riuscita e 0 run attivi)
- B9 medio timeout riavvio 120 s · corretto (360 s)
- B10/B11 medio patch 16/12 non sorvegliate · corretto (controllo in lettura)
- Password DB in chiaro in 3 posti · corretto (secret paperclip-db)
- Timer controllo senza Persistent · corretto
C — query costi
- C1 critico listino Opus 4/Sonnet 4 · corretto in confronto2.sql, prove-agenti.sql e token-ledger/prices.json (Opus e Sonnet)
- C2 alto cache Opus 1h (8 $/M) non distinta · corretto (6,64 $/M misto)
- C3 alto base 29,2/25,6 $/h era la finestra 15:18-19:55; col listino giusto 5,8 e 5,3 · corretto
- C4 medio obiettivo 20-30 $/h espresso col listino sbagliato: quello vero ≈ 9-13 $/h · da decidere Eros
- C5 medio run a zero token nelle medie · corretto
- C6 medio giornata in corso divisa per 24 h · corretto
- C7-C14 bassi script di analisi storici · non corretti (solo analisi passate)
D — registro KRE-24731 (HEAD 1afa0808, in mano a WebDeveloper)
- Fable RESPINTO T6. Dopo i commit: difetti 2 e 7 risolti, 1-3-5-6-8 parziali, 4 no (246 su 255 «consegnato»).
- Nuovi: RICHIESTA esclusi (44 ticket, 191 file), versione file instabile, tutte le versioni «consegnata», v1 dalla creazione, riaperture 3.970 contro 1.347, 35 figli separati, 322 tecnici/anteprime come finali, 728 MB riletti a giro anche da /mnt/backup.
- Passati a WebDeveloper sul ticket (commento 16/12). Non corretti da me: lui sta lavorando su quel codice.
- Decisione Eros 16/12: un figlio entra nel contenuto solo se produce un file o una versione.
E — config agenti
- E1 critico alle 03:00 la coda notturna toglieva la sezione «Economia dei run video» · corretto nei .prossima
- E2 alto CLAUDE.md permetteva in_review, 83 AGENTS.md lo vietano · corretto
- E3 medio AGENTS.md video dicevano Opus e «Creato con: claude-opus-5-5» · corretto nei .prossima (attivi alle 03:00)
- E4 medio «lascia in_progress» contro regola 1 · corretto (figlio «prossimo:»)
- E5 medio soglia 300K misura somma turni, non contesto · informativo
- E6 medio Medico senza modello fisso, gira su Opus · decide Eros
- E7 medio timeout 45 min: 20 run VideoEditor oltre 45 min nell'ultima settimana · decide Eros (fa parte della prova)
- E8 basso backup config video con env oscurati · usare revisioni 4faaafdd/1f90e138
- E9 basso regole operative solo nel dettaglio, percorso relativo · corretto (percorso assoluto + 3 righe)
- E10 basso ContentCreator e ContentExec su Opus · decide Eros

## Azioni fatte
- Riavvio Paperclip 21:40:45 con 0 run attivi; API 200; 0 errori pk-filtro dopo l'avvio; drop-in 80 attivo senza promoted e disposition_repair.
- Commit: PaperClip d41dc4e453 (push), ~/.claude 0f048f3 e bf8d365, paperclip-patch a01f020, token-ledger 6263600.

## Decisioni per Eros
1. Nuovo obiettivo costi: 9-13 $/h (livello 07-09/12 con listino giusto) invece di 20-30.
2. Prova avvio leggero (Sabrina, Greta, Medico): dati insufficienti, valutare il 17/12 sera.
3. Prova video Sonnet + timeout 45 min: 1 run dopo il cambio; rischio timeout su render lunghi (E7).
4. Medico su Opus (E6), ContentCreator/ContentExec su Opus (E10).
5. Causa nel core dei retry dopo uno scarto (A1): indagare o lasciare la mitigazione.

## Non verificato
- Prezzi Haiku 5.5 e Fable (dati CLI ambigui): prices.json lasciato invariato.
- Invio reale Telegram della sentinella nuova e creazione ticket del controllo (gira alle 08:20).
- Applicazione dei .prossima alle 03:00 (dry-run OK).
- Causa esatta nel core del retry dopo cancellazione.

## Fonti
- audit-bug-20261216/A-patch-dist.md, B-strumenti.md, C-query-costi.md, D-registro-kre24731.md, E-config-agenti.md, A-correzioni.diff, B-correzioni.diff
- script/confronto2.sql, script/prove-agenti.sql
