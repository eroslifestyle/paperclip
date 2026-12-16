# Project Global TOD — PaperClip

**Main HEAD**: 2763e3229e · **Branch**: upgrade/upstream-sync · **Updated**: 2026-12-16 23:01

## ✅ Done (ultimi 30, evidence-gated)

- TOKEN-16-12-SERA (2026-12-16 23:00): audit 42 bug corretto (`d41dc4e453`, `9d59ce95a3`, `2763e3229e`); fix A1 scarti filtro + avvio leggero a tutti (paperclip-patch `75fcd1c`), prova Haiku routine (`dc606c0`), riavvio 22:28:25; token/h −40% (27,1 M contro 45,5 M); SDK agenti 0.3.350; agente VerificatoreFable + timer innesco-fable → checkpoint CP_20261216_2301.md
- SENTINELLA-PASSWORD (`bf8d365`, `0f048f3` ~/.claude, 2026-12-16): password DB via `secret run paperclip-db`
- TOKEN-16-12 (2026-12-16, patch al dist e config, nessun commit: le patch stanno fuori dal repo): filtro «nessuna azione» + `issue_execution_promoted`; `~/.paperclip/CLAUDE.md` da 20.296 a 9.306 byte; controllo-stato-fine-run alle 08:20; VideoEditor/MotionDesigner su Sonnet con timeout 2700 e regole nuove in AGENTS.md; avvio leggero + soglia 300K su Sabrina/Greta/Medico (prova). Riavvio 19:55:10 → progetti/PaperClip/sessioni/2026-12-16-ottimizzazione-token-filtro-avvio-leggero-agenti-video.md

- SPRECHI-5-CORREZIONI (2026-12-14): attese cliente `3da09efad` + dispatcher `99e09aa`; blocchi una volta `32d8136` ~/.claude; breakpoint cache router `680a9e0`; Boss senza eco (AGENTS.md); risvegli lenti 5 min `3da09efad`. Paperclip riavviato 11:22:27 → progetti/PaperClip/sessioni/2026-12-14-sprechi-flusso-agenti-cinque-correzioni-misura.md
- MISURA-SPRECHI (`cc38ad5be` + sentinella `9d71712` ~/.claude, 2026-12-14): misura giornaliera 07:20 prima/dopo, `--prova` exit 0, report OK a 390/1280 px
- HYPERRESEARCH-RIMOSSO (nessun commit: file mai versionati, 2026-12-14): archivio `.claude/archivio-hyperresearch-20261214.tar.gz`

- ALWAYS-ON-DEBOUNCE (`d40c2abb2`, 2026-12-02): patch debounce risvegli 90 s applicata, Paperclip riavviato 20:39:06, `--check` = applicata
- ALWAYS-ON-MEMORIA (`c0e7ca8d3`, 2026-12-02): memoria standard 89/89 agenti
- ALWAYS-ON-SOGNO (`9f29859ec`, 2026-12-02): sogno-memoria + timer pk-sogno-memoria 03:30
- ALWAYS-ON-USCITA (nessun commit, PragmaKreative non versionato, 2026-12-02): coda notifiche + riepilogo 13:00/19:00
- ALWAYS-ON-IRREVERSIBILI (`b0fe108` ~/.claude, solo locale, 2026-12-02): hook conferma azioni irreversibili
- KRE-8247 (`e764fbcea`, 2026-11-23)
- G29 (`acfdc51`, 2026-11-28)
- ACCOUNT-EROS (nessun commit, backup ~/.paperclip/backup-account-giorgio-20261128)
- VW-BACKEND (`836a338`)
- VW-CATALOGO (`d2d0967`)
- VW-PULIZIA-TEST (`59f9773`)
- N8N-F0 (esito nel piano)
- VPS-CONTABO-VAULT (voce Vaultwarden salvata)
- VPS-F1 (nessun commit, 2026-11-28): VPS rinominata pk-n8n, Tailscale 100.68.218.73; `ssh -o PasswordAuthentication=no -o PubkeyAuthentication=no root@77.216.142.10` → Connection timed out; `ufw status` = active (tailscale0, 41641/udp, 80, 443); sshd -T: permitrootlogin no, passwordauthentication no, allowusers mrxxx; fail2ban sshd attivo; xrdp solo 127.0.0.1:3389, sesman «Session started successfully for user mrxxx»; password root e mrxxx ruotate su Vaultwarden + secret `pk-n8n`; icona ~/Scrivania/PK-n8n-RDP.desktop → ~/.local/bin/pk-n8n-rdp
- SECRET-SET-MASK (`77af975` ~/.claude): mask() mostra solo la lunghezza; test_secret e test_vw_backend passati
- FILE-CHIARO (nessun commit, 2026-11-28): 14 .env importati in 14 namespace `secret` (313 chiavi, 0 diverse), poi svuotati (solo nomi + intestazione namespace, 0 valori rimasti); backup vault-20261128-1745.enc; Vaultwarden sincronizzato (16 creati, 1 aggiornato, hash OK). TLS: 6 cartelle letsencrypt-config/le-config cancellate da .migrato-KRE-1972 e tmp-kre10701 dopo verifica che 6 privkey + 6 chiavi account ACME sono su Vaultwarden
- N8N-F1 (`bbc7dcf` PragmaKreative/automazioni-n8n, 2026-11-28): stack n8n 2.49.8 su pk-n8n; https://n8n.pragmakreative.com/webhook/test → {"ok":true} anche dopo reboot; resto 404; editor solo tailnet; backup VPS 02:30 + pull leobox 03:30, ripristino provato (180 tabelle)
- SE-FIX (`0ff7237` PragmaKreative/social-engine, 2026-11-28): controllo piano in social_engine/core/piano.py (niente import da percorso leobox, fail-closed, cache per ciclo), regole QC Bluesky; test sviluppo/social-engine/tests 1397 passed 37 skipped 0 failed; prova a secco connettori reali senza rete 11/11 OK (sviluppo/social-engine/scripts/prova_secco_piattaforme.py); controllo reale sul gestionale: keyok/nipec OK, collaudo-supporto rifiutato
- N8N-F2 (`78103243`+`9ab5ca7f` gestionale su feat/pragma-soc6, KRE-13354 done; `39dd3cc`+`557bcfd` automazioni-n8n, 2026-11-28): portale binario-eventi?cursore (chiave n8n separata, senza cursore identico byte per byte), n8n-azioni.php (binario_avanza/pubblicazione_esito, idempotenza+audit), 048 trigger contenuti_eventi sui 10 DB keyoshwu_*; ponti leobox stato GPU :8796 e Paperclip :3443 solo da pk-n8n (nftables); n8n: credenziale portale + sotto-workflow crea-ticket (idempotencyKey nativo). Verifica da pk-n8n: 409 transizione, replay, 422, 401

- PAPERCLIP-RIAVVIO (nessun commit di codice, 2026-11-28): `systemctl --user restart paperclipai.service` alle 20:35 UTC su decisione di Eros (4 esecuzioni attive: 3 WebDeveloper concluse succeeded, 1 AutomationEngineer cancelled «ACP agent disconnected», ticket KRE-13398 resta in_progress e assegnato); health locale ok processStartedAt 20:36:00Z; da pk-n8n `curl -H 'Host: 100.71.178.53:3443' http://100.71.178.53:3443/api/health` → 200 (prima 403), con Host 127.0.0.1:3100 → 200
- CSBRIDGE-SYNC (`5447dcd` CS_Bridge_360, pubblicato, 2026-11-29): `csbridge_cp_pg` ricreato da /mnt/nvme2/projects/Progetti/CS_Bridge_360/control-plane (label working_dir su nvme2), porta `127.0.0.1:5433` (da IP LAN 192.168.1.230 chiusa), stesso volume `control-plane_csbridge_pg` (61 tabelle e 5 DB prima e dopo), restart always nel compose. La password scritta nel compose è stata ruotata: ruolo csbridge su `secret csbridge-control-plane.CSBRIDGE_DEV_PG_PASSWORD`; nuova OK, vecchia rifiutata. Avvio: `secret run csbridge-control-plane -- docker compose up -d`
- VAULT-ADD (`79b064a` ~/.claude, solo locale: nessun remote, 2026-11-29): `bw encode` sostituito con `base64 -w0`, un solo sblocco; `printf x | vault-add prova-vault-add claude` → salvata senza chiedere password, valore letto = x, voce eliminata. pk-n8n.N8N_PORTALE_API_KEY e csbridge-control-plane.CSBRIDGE_DEV_PG_PASSWORD su Vaultwarden via `secret-vw-export.py` (creati 2, aggiornati 7, invariati 174; verifica hash OK su 184 namespace / 1219 chiavi)
- VW-PULIZIA (nessun commit, 2026-11-29): raccolta «Credenziali Claude» TENUTA (destinazione di vault-add). I due export in chiaro cifrati AES-256-CBC PBKDF2 600000 con `vault-backup.PASSPHRASE` in /mnt/backup/backup/secrets/vaultwarden-export-*.json.enc, decifratura = sha256 originale, poi `shred -u` degli originali (0 export in ~/.secrets). Backup TPM nuovo vault-20261129-0619.enc
- APP-STATO (nessun commit: cartella non in git, 2026-11-29): `PragmaKreative/marketing/libreria/api-social/report-app-meta-tiktok-20261129.md` + 7 prove `prove/app-stato-*-20261129.png`. Publisher: review del 06/11 chiusa il 22/11, 13 approvati, rifiutati Human Agent e pages_manage_engagement (solo screencast); invio ads del 27/11 in analisi. Omnia: invio del 19/11 approvato. TikTok PK: Live, Direct Post ancora Under review; KeyOk Social rifiutata il 18/10. Ghost chiuso, copia profilo cancellata

## 🔄 In Progress (max 5)

- None

## ⬜ Backlog (in ordine di priorità)

- TOKEN-CONFRONTO-17-12 (P1, sera del 17/12): giornata intera contro 07-13/12, più esito delle prove avvio leggero e agenti video.
  Comando: `cd sviluppo/pk-ops/analisi-token-20261216/script && bash pq.sh -A -F ' | ' -f token.sql` (in TOKEN, non in dollari: aggiungere la finestra del 17/12)
  Done when: tabella consegnata a Eros, decisione su estensione o ritorno indietro delle prove.
- REGISTRO-KRE-24731 (P1): verdetto «FABLE: RESPINTO T6» pubblicato il 16/12 alle 23:10. Far decidere a Eros D5/D6 (raccomandazioni in `sviluppo/pk-ops/analisi-token-20261216/audit-bug-20261216/F-fable-t6-giro2.md`). Il giro 3 lo verifica VerificatoreFable in automatico.
  Done when: commento «FABLE: … T6» su KRE-24731.
- API-FABLE-DA-CLAUDE (P2): Eros ha chiesto «API per usare VerificatoreFable da Claude», ma la forma non è chiarita (comando, MCP o HTTP). Chiedere a Eros.
- FALLITI-TOKEN-SCADUTO (P2): rimedi da `sviluppo/pk-ops/analisi-token-20261216/analisi-run-falliti.md`, da decidere con Eros.
- MONITOR-VIA-SCRIPT (P3): punto 1 del piano del 16/12, non costruito.

- MISURA-SPRECHI-VERIFICA (P1, dal 2026-12-15 07:20): leggere `~/.local/share/pk-misura-sprechi/ultima.json` e il report; correggere partendo dai colpevoli delle categorie peggiorate. Done when: 3 giorni di misura senza peggioramenti o correzioni mirate fatte.
- MCP-PROJECT-TOOLS-500 (P2): `POST /api/mcp/project-tools` risponde 500 a ogni avvio agente (1.503 volte la mattina del 14/12).

1. DEBOUNCE-VERIFICA (P1, dal 2026-12-03 20:40): confronto run 24h dopo la patch con 1.447 / 706 Boss.
   - Comando: cd /mnt/nvme2/projects/Progetti/PaperClip && secret run paperclip-db -- python3 /tmp/pcq.py "select count(*) from heartbeat_runs where created_at > now() - interval '24 hours'"
   - Done when: numeri totali e di Boss riportati a Eros con il confronto.

2. SOGNO-VERIFICA (P2, 2026-12-03 mattina): controllo del primo giro notturno.
   - Comando: tail -20 /home/mrxxx/.paperclip/logs/sogno-memoria.jsonl; systemctl --user status pk-sogno-memoria.service --no-pager
   - Done when: log del 03/12 presente senza errori.

3. IRREVERSIBILI-REVISIONE (P2, dopo qualche giorno): leggere il log e decidere con Eros se gli invii ai clienti passano a blocca.
   - Comando: tail -50 /home/mrxxx/.claude/logs/paperclip_azioni_irreversibili.jsonl
   - Done when: decisione di Eros registrata nel config.

4. CACHE-CLAUDEMD (P3, opzionale): spostare ~/.paperclip/CLAUDE.md nel prompt di sistema, solo se la quota resta stretta dopo DEBOUNCE-VERIFICA.
   - Comando: wc -c /home/mrxxx/.paperclip/CLAUDE.md
   - Done when: decisione di Eros dopo DEBOUNCE-VERIFICA.

5. SE-DRIFT (P1) il 28/11 20:21-20:22 un'altra sessione ha cambiato sul server pk-db tre file del social-engine (`connectors/instagram_accounts.py`, `connectors/instagram.py`, `core/api/social_accounts.py`, collegamento OAuth Instagram) che non sono in nessun ramo git. Riportarli nel repo, poi deploy di SE-FIX (`0ff7237`, oggi NON installato: versione `XT4-25c0343-202611281728`).
   - Comando: for f in social_engine/connectors/instagram_accounts.py social_engine/connectors/instagram.py social_engine/core/api/social_accounts.py; do ssh pk-db sha256sum /opt/social-engine/$f; sha256sum $f; done  (dal repo social-engine)
   - Done when: hash server = hash di un commit git; `ssh pk-db test -f /opt/social-engine/social_engine/core/piano.py` ok; `/health` 200.

6. N8N-F3 (P1) pubblicazione via social-engine pilotata da n8n. Il social-engine gira già su pk-db (`pkse-api` + `pkse-worker`, `PKSE_DRY_RUN=1`): proposta registrata nel piano (resta su pk-db, n8n lo chiama via https://social.pragmakreative.com con Bearer e chiave admin dedicata in `secret pk-n8n`). Attende l'ok di Eros e SE-DRIFT.
   - Comando: grep -n -A3 'Decisione proposta per F3' /home/mrxxx/.claude/plans/twinkly-greeting-shell.md
   - Done when: piano F3 approvato da Eros.

7. COINEMPIRE-AVVIO (P2, alla riaccensione) coinempire-prod.service + docker-compose.prod.yml leggono env_file svuotati: prima di riaccendere, ExecStartPre con `secret file` per coinempire-docker/backend-prod/web-prod e env_file puntati al tmpfs.
   - Done when: `systemctl start coinempire-prod` parte con i valori da `secret`.

8. PORTALE-PK-PULIZIA (P3) due tabelle vuote (contenuti_eventi, n8n_azioni) restano in pk_gestionale, pk_portale_keyok, pk_portale_gaia dopo la 048 applicata per errore; le elimina Eros (l'hook blocca l'agente).
   - Done when: tabelle assenti dai 3 DB pk_*.

## 🚫 Deferred / Blocked / Waived

- VPS-PAPERCLIP migrazione Paperclip su VPS: in pausa per decisione di Eros del 28/11.
