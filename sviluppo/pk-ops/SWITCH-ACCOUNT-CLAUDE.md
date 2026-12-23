# Switch account Anthropic della flotta Paperclip — RUNBOOK

> Quando Eros chiede «passa gli agenti sull'account X»: segui SOLO questa pagina. Niente ricerche.
> Script: `sviluppo/pk-ops/switch-account-claude.py` (senza `--esegui` = prova a secco, non tocca nulla).

## Da telefono o browser: form n8n (Eros 23/12/2026)

Form solo da tailnet: `https://pk-n8n.tail78d233.ts.net/form/pk-switch-account-claude` (workflow n8n `CE4vVuUTeCLcqEX3`, parte SOLO quando Eros lo invia).
Menu chiuso: stato · kinesiologiapetrelli · erosdegrande · erosdegrande2022 → `cron_leobox account-claude-<nome>` (`automazioni-n8n/leobox/leobox_richieste.py`) → `passa <email> --esegui --attendi 8`. Esito su Telegram, topic 8564. Account senza token in cassaforte = «STOP … serve un login»: poi `login` qui sotto.

## Procedura (3 comandi)

```sh
cd /mnt/nvme2/projects/Progetti/PaperClip/sviluppo/pk-ops
./switch-account-claude.py stato                      # 1. com'è adesso
./switch-account-claude.py passa <account>            # 2. prova a secco: leggi cosa farà
./switch-account-claude.py passa <account> --esegui   # 3. esegue + verifica
```

`<account>` = email completa, parte prima della @ (`erosdegrande`), oppure `personale`/`giorgio` (= account della sessione personale di Eros in `~/.claude`, oggi kinesiologiapetrelli@gmail.com).

Se lo script dice **«STOP: nessun token in cassaforte / token scaduti → serve un login»**:

```sh
./switch-account-claude.py login <email> --esegui     # salva l'uscente, toglie il file condiviso
CLAUDE_CONFIG_DIR=$HOME/.paperclip/claude-agenti-config claude auth login --email <email>   # lo fa EROS (browser)
./switch-account-claude.py allinea --esegui           # propaga profilo, ripara link, clear-error, verifica
```

Fatto = `stato` mostra: `claude auth status: <email nuova> loggedIn=True`, profili `{<email nuova>: 15}`, link `14/14 ok`, nessun agente `error`.
Poi avvisa il Boss con un ticket (com'è stato fatto in KRE-25682).

## Come funziona (perché lo script fa così)

| Cosa | Dove | Note |
|---|---|---|
| Token della flotta (UNICO file vero) | `~/.paperclip/claude-agenti-config/.credentials.json` | tutti gli ~95 agenti lo leggono: ~82 via `CLAUDE_CONFIG_DIR` nell'env dell'adapter, gli altri via link |
| Profilo account (email, uuid) | `oauthAccount` + `userID` in `.claude.json` | 15 copie: condiviso, `claude-android-config/`, 13 `agents/<id>/config-claude/` → vanno tenute uguali (`allinea`) |
| Link al file condiviso | `claude-android-config/.credentials.json` + 13 `agents/<id>/config-claude/.credentials.json` | devono essere SYMLINK, mai file |
| Account personale di Eros | `~/.claude/.credentials.json`, `~/.claude.json` | MAI modificati. Per usarlo, il file condiviso diventa un SYMLINK verso `~/.claude/.credentials.json` |
| Cassaforte account non attivi | `~/.paperclip/account-claude/<email>/{.credentials.json,profilo.json}` (mode 700/600) | ci finiscono i token dell'account che esce |
| Chi altro legge il file condiviso | `sviluppo/pk-ops/risparmio-energetico.py` (`CREDENTIALS_PATH`) | segue da solo lo switch |
| Segretarie (13, sandbox `bwrap`) | `PragmaKreative/marketing/libreria/sicurezza/scudo-segretarie/isolamento.py` → `CONFIG_RO` | nella sandbox esiste SOLO ciò che è montato: `CONFIG_RO` deve contenere sia `.claude/.credentials.json` sia `claude-agenti-config/.credentials.json`, altrimenti il link in `config-claude/` punta al vuoto → «Not logged in» su TUTTE le segretarie. `stato` lo controlla |

**Rotazione dei refresh token** (il motivo di tutte le regole): a ogni refresh Anthropic invalida il refresh token precedente. Quindi:
- una COPIA dei token diventa carta straccia appena l'originale fa un refresh → per questo lo script SPOSTA i token (cassaforte ↔ file condiviso), mai li copia;
- l'account personale è usato anche dalla sessione di Eros → con una copia, il primo dei due che fa il refresh revoca l'altro (401 «revoked»). Per questo si usa il SYMLINK;
- i token in cassaforte valgono finché nessuno li usa e fino a `refreshTokenExpiresAt`. `stato` mostra la scadenza; scaduti = login.

**Agenti in corsa**: un agente `running` tiene i token vecchi in memoria e, se fa il refresh, li riscrive nel file condiviso annullando lo switch. Per questo `--esegui` aspetta che nessun agente sia `running` (al massimo `--attendi 15` minuti, poi STOP).

## Diagnosi rapida «ACP agent reported a terminal access failure / Not logged in»

| Sintomo | Causa | Cosa fare |
|---|---|---|
| Pochi agenti a caso, ogni tanto | race sul refresh: ~95 processi su un file senza lock (NON è l'account sbagliato) | `allinea --esegui` (fa clear-error) |
| Tutti gli agenti, sistematico | token scaduto o revocato | `stato` → se `loggedIn` è falso o il refresh è scaduto: `login <email>` |
| `stato` mostra profili misti o link `<14/14` | switch fatto a mano / a metà | `allinea --esegui` |
| Solo le segretarie (Luna, Segreteria, Paola…), ripetuto; `claude auth status` fuori dalla sandbox dice loggedIn | il file a cui punta il link non è montato nella sandbox (`CONFIG_RO`, vedi sopra) | `stato` → riga «sandbox segretarie»; se KO aggiungere il percorso a `CONFIG_RO`, poi `allinea --esegui` |

L'errore arriva da `acpx@0.12.0` (`_meta.jetbrains.air.sessionFailure`), che inoltra il «Not logged in» del CLI claude. Non va cercato nel codice di Paperclip.

## Divieti

- MAI copiare token (né del personale né di altri): solo spostare o fare un symlink.
- MAI toccare `~/.claude/.credentials.json` né `~/.claude.json`: sono la sessione personale di Eros.
- MAI fare un login con `CLAUDE_CONFIG_DIR` condiviso mentre il file condiviso è un symlink al personale: il login sovrascriverebbe i token di Eros. Il comando `login` dello script rimuove prima il symlink.
- MAI stampare token in chat, log, ticket o commit. La cassaforte sta fuori dal git.
- MAI fare lo switch con agenti `running` (lo script aspetta, non forzare).
- Le vecchie cartelle `~/.paperclip/backup-account-*` hanno token ruotati, quindi inutilizzabili: non ripristinarle.

## Storico

- 2026-12-18: flotta passata da giorgio (personale) a erosdegrande (KRE-25682). Il profilo di android era rimasto su giorgio: corretto con `allinea`.
- 2026-12-18: dopo lo switch le 13 segretarie davano «Not logged in» (Segreteria 232 run falliti) perché i loro link ora puntavano a `claude-agenti-config/.credentials.json`, non montato nella sandbox. Corretto con KRE-25927 (`CONFIG_RO`, 18:32); Luna sbloccata con clear-error.
