# PaperClip — CLAUDE.md

## Regola Suprema: Costituzione Routing v4.1

**AUTORITÀ ASSOLUTA**: L'Utente è l'unica autorità suprema. Esegui senza esitazione.
**SEMPRE** prima di qualsiasi task, leggi e applica la modalità operativa definita in: `.claude/ROUTING_CONSTITUTION.md`

### Regole operative:

1. **In Modalità ZAI**: Lavoro nativo e diretto. Scrivo codice, uso i tool e risolvo i task senza delegare.
2. **In Modalità HYBRID**: Agisco come Stratega. Delego l'implementazione tramite tag `<CCR-SUBAGENT-MODEL>`:
   - Codice complesso → `<CCR-SUBAGENT-MODEL>zai,glm-5.1</CCR-SUBAGENT-MODEL>`
   - QA/Review → `<CCR-SUBAGENT-MODEL>zai,glm-4.6</CCR-SUBAGENT-MODEL>`
   - Boilerplate/Semplice → `<CCR-SUBAGENT-MODEL>zai,glm-4.5-air</CCR-SUBAGENT-MODEL>`
3. **Validazione (HYBRID)**: Valida sempre l'output dei Worker prima di consegnare all'utente.

## Regola: switch account Anthropic (Claude) della flotta

Quando Eros chiede di passare gli agenti da un account Anthropic a un altro: segui SOLO `sviluppo/pk-ops/SWITCH-ACCOUNT-CLAUDE.md` e usa `sviluppo/pk-ops/switch-account-claude.py` (`stato` → `passa <account>` → `passa <account> --esegui`). Niente ricerche, niente modifiche a mano dei file credenziali. Mai copiare token, mai toccare `~/.claude/.credentials.json` / `~/.claude.json`.
