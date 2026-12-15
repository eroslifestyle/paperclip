#!/usr/bin/env python3
"""Standard di memoria per agenti Paperclip (idempotente).

Crea lo scheletro memoria-claude/ (solo file mancanti) e accoda il blocco
in instructions/AGENTS.md.prossima. AGENTS.md non viene mai toccato.
Uso: memoria-standard.py [--dry-run | --check] [--radice PATH]
"""
from __future__ import annotations

import argparse
import os
import sys
import tempfile
from pathlib import Path

AGENTS_ROOT = Path(
    "/home/mrxxx/.paperclip/instances/default/companies/"
    "8c8b98d0-d9ad-4ef5-a1c6-76d389a431ed/agents"
)
MARKER = "<!-- pk-memoria-standard:inizio -->"
RIFERITO_LINE = "- [Già riferito a Eros](riferito.md) — cosa hai già detto, non ripeterlo"
MEMORY_NUOVO = (
    "# Indice memoria\n\n"
    "Una riga per file: `- [titolo](file.md) — a cosa serve`.\n\n"
    + RIFERITO_LINE + "\n"
)
RIFERITO_NUOVO = "# Già riferito a Eros (ultimi 30, il più recente in fondo)\n\n"
README_NOTE = "Note su Eros e clienti: preferenze, correzioni.\n"
README_PROGRESSI = (
    "Un file per ticket aperto: KRE-N.md con Fatto / Decisioni valide / Resta (stesse sezioni di pk-agenti pratica note). "
    "Cancellalo a ticket chiuso.\n"
)
# File dello scheletro creati solo se mancanti (path relativo a memoria-claude/).
SCHELETRO_FILES = (
    ("riferito.md", RIFERITO_NUOVO),
    ("note/README.md", README_NOTE),
    ("progressi/README.md", README_PROGRESSI),
)
BLOCK = """<!-- pk-memoria-standard:inizio -->
## Memoria tra un run e l'altro
- La tua memoria automatica (MEMORY.md si carica da solo) e' l'unica cosa che sopravvive tra i run: ogni run riparte da zero.
- MEMORY.md = solo indice, una riga per file.
- riferito.md = cosa hai gia' detto a Eros: leggilo prima di scrivergli e non ripetere.
- progressi/KRE-N.md per ogni ticket che dura piu' di un run: Fatto / Decisioni valide / Resta (copia con pk-agenti pratica note). Aggiornalo a fine run, cancellalo a ticket chiuso.
- note/ = cosa hai imparato su Eros e sui clienti (preferenze, correzioni).
- Salva solo cio' che non puoi ritrovare: per cio' che sta gia' nel ticket o nel repo scrivi il puntatore, non la copia.

## Messaggi a Eros
- notifica-fondatore.py mette in coda per il riepilogo delle 13:00 e 19:00. Usa --priorita urgente solo per: lavoro bloccato, scadenza di oggi, errore in produzione, richiesta di approvazione.
<!-- pk-memoria-standard:fine -->"""


def _create(path: Path, content: str, dry: bool) -> None:
    """Crea un file nuovo in modo esclusivo (mode 'x': mai sovrascrittura)."""
    if dry:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as handle:
        handle.write(content)


def _write_atomic(path: Path, text: str) -> None:
    """Scrive il file via temp nella stessa dir e os.replace (atomico)."""
    file_descriptor, temp_name = tempfile.mkstemp(
        dir=path.parent, prefix=path.name + ".", suffix=".tmp"
    )
    try:
        with os.fdopen(file_descriptor, "w", encoding="utf-8") as handle:
            handle.write(text)
        os.replace(temp_name, path)
    except BaseException:
        if os.path.exists(temp_name):
            os.unlink(temp_name)
        raise


def _memory_index_action(index: Path, dry: bool) -> str | None:
    """Crea MEMORY.md o accoda solo la riga riferito se manca."""
    if not index.exists():
        _create(index, MEMORY_NUOVO, dry)
        return "crea MEMORY.md"
    text = index.read_text(encoding="utf-8")
    if "riferito.md" in text:
        return None
    if not dry:
        separator = "\n" if text and not text.endswith("\n") else ""
        with index.open("a", encoding="utf-8") as handle:
            handle.write(separator + RIFERITO_LINE + "\n")
    return "accoda riga riferito a MEMORY.md"


def skeleton_actions(memory_dir: Path, dry: bool) -> list[str]:
    """Crea i file mancanti dello scheletro memoria-claude/."""
    actions: list[str] = []
    index_action = _memory_index_action(memory_dir / "MEMORY.md", dry)
    if index_action:
        actions.append(index_action)
    for relative, content in SCHELETRO_FILES:
        target = memory_dir / relative
        if not target.exists():
            _create(target, content, dry)
            actions.append(f"crea {relative}")
    return actions


def instructions_action(agent_dir: Path, dry: bool) -> str | None:
    """Scrive AGENTS.md.prossima = base + blocco, se il marker manca."""
    instructions = agent_dir / "instructions"
    prossima = instructions / "AGENTS.md.prossima"
    base_path = prossima if prossima.exists() else instructions / "AGENTS.md"
    base = base_path.read_text(encoding="utf-8")
    if MARKER in base:
        return None
    if not dry:
        _write_atomic(prossima, base.rstrip() + "\n\n" + BLOCK + "\n")
    return "scrivi AGENTS.md.prossima (blocco)"


def process_agent(agent_dir: Path, dry: bool) -> list[str]:
    """Applica tutte le azioni a un singolo agente e le restituisce."""
    actions = skeleton_actions(agent_dir / "memoria-claude", dry)
    instructions_result = instructions_action(agent_dir, dry)
    if instructions_result:
        actions.append(instructions_result)
    return actions


def has_agents_md(agent_dir: Path) -> bool:
    """True se l'agente ha instructions/AGENTS.md."""
    return (agent_dir / "instructions" / "AGENTS.md").is_file()


def list_agent_dirs(radice: Path) -> list[Path]:
    """Elenca le cartelle agente ordinate per nome."""
    return sorted(path for path in radice.iterdir() if path.is_dir())


def is_conforme(agent_dir: Path) -> bool:
    """Scheletro completo E marker presente in AGENTS.md o in .prossima."""
    memory_dir = agent_dir / "memoria-claude"
    index = memory_dir / "MEMORY.md"
    skeleton_ok = (
        index.exists()
        and "riferito.md" in index.read_text(encoding="utf-8")
        and all((memory_dir / relative).exists() for relative, _ in SCHELETRO_FILES)
    )
    instructions = agent_dir / "instructions"
    marker_ok = any(
        MARKER in path.read_text(encoding="utf-8")
        for path in (instructions / "AGENTS.md", instructions / "AGENTS.md.prossima")
        if path.exists()
    )
    return skeleton_ok and marker_ok


def check(radice: Path) -> int:
    """Stampa quanti agenti sono conformi; exit 0 solo se tutti lo sono."""
    agents = [path for path in list_agent_dirs(radice) if has_agents_md(path)]
    conformi = sum(1 for agent in agents if is_conforme(agent))
    print(f"{conformi}/{len(agents)} agenti conformi")
    return 0 if conformi == len(agents) else 1


def run(radice: Path, dry: bool) -> dict[str, int]:
    """Applica lo standard a tutti gli agenti con AGENTS.md e riepiloga."""
    totals = {"agenti": 0, "saltati": 0, "azioni": 0, "prossima": 0}
    for agent_dir in list_agent_dirs(radice):
        if not has_agents_md(agent_dir):
            totals["saltati"] += 1
            continue
        totals["agenti"] += 1
        actions = process_agent(agent_dir, dry)
        totals["azioni"] += len(actions)
        totals["prossima"] += sum(1 for action in actions if "prossima" in action)
        if dry and actions:
            print(f"{agent_dir.name[:8]}: {', '.join(actions)}")
    return totals


def main(argv: list[str] | None = None) -> int:
    """Punto d'ingresso CLI."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dry-run", action="store_true", help="mostra senza scrivere")
    parser.add_argument("--check", action="store_true", help="verifica conformita")
    parser.add_argument("--radice", type=Path, default=AGENTS_ROOT, help="radice agenti")
    args = parser.parse_args(argv)
    if args.check:
        return check(args.radice)
    totals = run(args.radice, args.dry_run)
    mode = "DRY-RUN" if args.dry_run else "REALE"
    print(
        f"[{mode}] agenti={totals['agenti']} saltati_senza_AGENTS={totals['saltati']} "
        f"azioni={totals['azioni']} prossima_scritti={totals['prossima']}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
