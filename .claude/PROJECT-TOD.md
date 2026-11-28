# Project Global TOD — PaperClip

**Main HEAD**: 5264988da · **Branch**: upgrade/upstream-sync · **Updated**: 2026-11-28 17:19

## ✅ Done (ultimi 30, evidence-gated)

- KRE-8247 (`e764fbcea`, 2026-11-23)
- G29 (`acfdc51`, 2026-11-28)
- ACCOUNT-EROS (nessun commit, backup ~/.paperclip/backup-account-giorgio-20261128)
- VW-BACKEND (`836a338`)
- VW-CATALOGO (`d2d0967`)
- VW-PULIZIA-TEST (`59f9773`)
- N8N-F0 (esito nel piano)
- VPS-CONTABO-VAULT (voce Vaultwarden salvata)

## 🔄 In Progress (max 5)

- None

## ⬜ Backlog (in ordine di priorità)

1. VPS-F1 (P0, serve via libera di Eros) hardening VPS n8n: utente non root, solo chiavi SSH, nuova password root salvata su Vaultwarden, ufw (solo Tailscale, 80, 443), fail2ban, Tailscale.
   - Comando: ssh root@77.216.142.10
   - Done when: `ssh -o PasswordAuthentication=no -o PubkeyAuthentication=no root@77.216.142.10` viene rifiutato, `ufw status` = active, voce Vaultwarden aggiornata con la nuova password.
   - Riferimento: /home/mrxxx/.claude/plans/twinkly-greeting-shell.md

2. FILE-CHIARO (P0) mettere in sicurezza i file ancora in chiaro: Coinempire 8 .env, CS_Bridge_360, Copier/CopyTrading, keyok-finance-hub-legacy, copie TLS in keyok/marketing/.migrato-KRE-1972 e SISTEMA/tmp-kre10701.
   - Comando: secret import <file> <namespace> (poi il servizio passa a `secret run <namespace> -- <comando>`)
   - Done when: il file .env non contiene più valori e il servizio parte con `secret run`.
   - Riferimento: /home/mrxxx/.claude/plans/twinkly-greeting-shell.md

3. SE-FIX (P1) riparare social-engine prima di F3: chiedere di chi sono le modifiche non committate, poi controllo_piano via API del gestionale invece dell'import locale, test verdi.
   - Comando: cd /mnt/nvme2/projects/Progetti/PragmaKreative/social-engine && git status --short
   - Done when: test del social-engine tutti verdi e prova a secco di pubblicazione per piattaforma riuscita.
   - Riferimento: /home/mrxxx/.claude/plans/twinkly-greeting-shell.md

4. APP-STATO (P1) rileggere dai pannelli lo stato delle app Meta e TikTok (report del 22/11 superato), con browser in modalità ghost e login di Eros.
   - Comando: ls /mnt/nvme2/projects/Progetti/PragmaKreative/marketing/libreria/api-social/
   - Done when: stato aggiornato scritto in PragmaKreative/marketing/libreria/api-social/.
   - Riferimento: /home/mrxxx/.claude/plans/twinkly-greeting-shell.md

5. VW-PULIZIA (P2) decidere con Eros se eliminare la raccolta vuota «Credenziali Claude» e i backup ~/.secrets/vaultwarden-export-20261128.json e ~/.secrets/vaultwarden-export-2026-11-28-pre-pulizia.json dopo la verifica.
   - Comando: ls -la /home/mrxxx/.secrets/ | grep vaultwarden-export
   - Done when: decisione registrata ed eseguita.
   - Riferimento: /home/mrxxx/.claude/plans/twinkly-greeting-shell.md

6. VAULT-ADD (P2) riparare ~/.local/bin/vault-add (sblocco unico invece di due paralleli).
   - Comando: sed -n 1,80p /home/mrxxx/.local/bin/vault
   - Done when: `printf 'x' | vault-add prova-vault-add claude` crea la voce senza chiedere la password, poi si elimina la voce di prova.
   - Riferimento: /home/mrxxx/.claude/plans/twinkly-greeting-shell.md

## 🚫 Deferred / Blocked / Waived

- VPS-PAPERCLIP migrazione Paperclip su VPS: in pausa per decisione di Eros del 28/11.
