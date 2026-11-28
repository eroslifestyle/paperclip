# Project Global TOD — PaperClip

**Main HEAD**: 5264988da · **Branch**: upgrade/upstream-sync · **Updated**: 2026-11-28 18:30

## ✅ Done (ultimi 30, evidence-gated)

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

## 🔄 In Progress (max 5)

- None

## ⬜ Backlog (in ordine di priorità)

1. SE-FIX (P1) riparare social-engine prima di F3: chiedere di chi sono le modifiche non committate, poi controllo_piano via API del gestionale invece dell'import locale, test verdi.
   - Comando: cd /mnt/nvme2/projects/Progetti/PragmaKreative/social-engine && git status --short
   - Done when: test del social-engine tutti verdi e prova a secco di pubblicazione per piattaforma riuscita.
   - Riferimento: /home/mrxxx/.claude/plans/twinkly-greeting-shell.md

2. APP-STATO (P1) rileggere dai pannelli lo stato delle app Meta e TikTok (report del 22/11 superato), con browser in modalità ghost e login di Eros.
   - Comando: ls /mnt/nvme2/projects/Progetti/PragmaKreative/marketing/libreria/api-social/
   - Done when: stato aggiornato scritto in PragmaKreative/marketing/libreria/api-social/.
   - Riferimento: /home/mrxxx/.claude/plans/twinkly-greeting-shell.md

3. VW-PULIZIA (P2) decidere con Eros se eliminare la raccolta vuota «Credenziali Claude» e i backup ~/.secrets/vaultwarden-export-20261128.json e ~/.secrets/vaultwarden-export-2026-11-28-pre-pulizia.json dopo la verifica.
   - Comando: ls -la /home/mrxxx/.secrets/ | grep vaultwarden-export
   - Done when: decisione registrata ed eseguita.
   - Riferimento: /home/mrxxx/.claude/plans/twinkly-greeting-shell.md

4. VAULT-ADD (P2) riparare ~/.local/bin/vault-add (sblocco unico invece di due paralleli).
   - Comando: sed -n 1,80p /home/mrxxx/.local/bin/vault
   - Done when: `printf 'x' | vault-add prova-vault-add claude` crea la voce senza chiedere la password, poi si elimina la voce di prova.
   - Riferimento: /home/mrxxx/.claude/plans/twinkly-greeting-shell.md

5. CSBRIDGE-SYNC (P1) il container `csbridge_cp_pg` (postgres:16, restart=always) gira dalla copia di CS_Bridge_360/control-plane nella cartella sincronizzata sotto /mnt/backup e pubblica 5433 su 0.0.0.0: servizio sotto /mnt/backup (vietato) e .env in chiaro in quella cartella (intoccabile). Serve decisione di Eros: spostarlo in /mnt/nvme2/projects/Progetti/CS_Bridge_360 con `secret file csbridge-control-plane`, porta su 127.0.0.1.
   - Comando: docker inspect csbridge_cp_pg --format '{{.Config.Labels}}'
   - Done when: container avviato da nvme2, porta legata a 127.0.0.1, nessun .env letto da /mnt/backup.

6. COINEMPIRE-AVVIO (P2, alla riaccensione) coinempire-prod.service + docker-compose.prod.yml leggono env_file svuotati: prima di riaccendere, ExecStartPre con `secret file` per coinempire-docker/backend-prod/web-prod e env_file puntati al tmpfs.
   - Done when: `systemctl start coinempire-prod` parte con i valori da `secret`.

## 🚫 Deferred / Blocked / Waived

- VPS-PAPERCLIP migrazione Paperclip su VPS: in pausa per decisione di Eros del 28/11.
