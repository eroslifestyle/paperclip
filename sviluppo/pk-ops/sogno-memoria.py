#!/usr/bin/env python3
"""Sogno notturno: pulizia e consolidamento della memoria degli agenti Paperclip.

Per ogni agente (dal piu' recente): cancella i progressi/KRE-N.md di ticket
done o cancelled. Se la memoria e' cambiata nelle ultime 24 h e supera la
soglia, fa backup tar.gz e la consolida con Claude (haiku), ripristinando dal
backup se perde troppo. Un record JSONL per agente nel log.
Uso: sogno-memoria.py [--dry-run] [--agente UUID] [--soglia-kb N] [--max-agenti N]
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

AGENTS_ROOT = Path(
    "/home/mrxxx/.paperclip/instances/default/companies/"
    "8c8b98d0-d9ad-4ef5-a1c6-76d389a431ed/agents"
)
STATO_ROOT = Path("/home/mrxxx/.paperclip")
CLAUDE_CONFIG_DIR = STATO_ROOT / "claude-agenti-config"
API_URL = "http://127.0.0.1:3100/api/issues/{key}"
API_TIMEOUT_S = 5
API_MAX_BYTES = 4 * 1024 * 1024
CLOSED_STATUSES = frozenset({"done", "cancelled"})
KRE_NAME = re.compile(r"KRE-\d+")
UUID_NAME = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
MEMORY_DIR_NAME = "memoria-claude"
RIFERITO_NAME = "riferito.md"
INDEX_NAME = "MEMORY.md"
DEFAULT_SOGLIA_KB = 24
DEFAULT_MAX_AGENTI = 10
KB_BYTES = 1024
RECENT_WINDOW_S = 24 * 3600
LLM_TIMEOUT_S = 600
LLM_MAX_TURNS = 40
LLM_MODEL = "claude-haiku-5-5"
LLM_TOOLS = "Read,Write,Edit,Glob"
SAFETY_MIN_RATIO = 0.30
BACKUP_KEEP_DAYS = 7
PROMPT = (
    "Sei il curatore della memoria di un agente. Lavori SOLO in questa cartella. "
    "La memoria da curare e' la directory corrente: MEMORY.md e gli altri file sono qui, "
    "non usare la tua memoria automatica e non cercare altrove. Comincia con Glob **/*.md. "
    "Obiettivo: memoria piu' corta e corretta. "
    "1) Unisci i file che parlano della stessa cosa. "
    "2) Togli le voci superate o contraddette: tieni la piu' recente. "
    "3) Dove un file copia dati che stanno in un ticket o in un repo, sostituisci "
    "con un puntatore (KRE-N o percorso). "
    "4) MEMORY.md resta un indice: una riga per file esistente, nessun link a file "
    "che non esistono. Non toccare riferito.md e la cartella progressi/. "
    "Non inventare nulla: solo riorganizzare cio' che c'e'. "
    "Alla fine scrivi una riga di riepilogo."
)


@dataclass(frozen=True)
class Opzioni:
    """Parametri di una esecuzione del sogno."""

    dry: bool
    forza: bool
    soglia_bytes: int
    claude: str | None
    stato: Path
    now: datetime

    @property
    def backup_root(self) -> Path:
        """Cartella dei backup giornalieri."""
        return self.stato / "backup-memoria"

    @property
    def log_file(self) -> Path:
        """File JSONL con un record per agente."""
        return self.stato / "logs" / "sogno-memoria.jsonl"


def fetch_status(key: str) -> str | None:
    """Stato del ticket via API loopback; None se sconosciuto (404, errore, rete)."""
    try:
        with urllib.request.urlopen(
            API_URL.format(key=key), timeout=API_TIMEOUT_S
        ) as response:
            return json.loads(response.read(API_MAX_BYTES)).get("status")
    except (urllib.error.URLError, OSError, ValueError, AttributeError):
        return None


def progressi_chiusi(memory_dir: Path) -> list[Path]:
    """Progressi di ticket done/cancelled. Stato sconosciuto = file tenuto."""
    cartella = memory_dir / "progressi"
    if not cartella.is_dir():
        return []
    return [
        file
        for file in sorted(cartella.glob("KRE-*.md"))
        if KRE_NAME.fullmatch(file.stem)
        and fetch_status(file.stem) in CLOSED_STATUSES
    ]


def last_mtime(memory_dir: Path) -> float:
    """Mtime piu' recente tra i file della memoria (0 se vuota)."""
    return max(
        (file.stat().st_mtime for file in memory_dir.rglob("*") if file.is_file()),
        default=0.0,
    )


def md_bytes(memory_dir: Path, skip: frozenset[Path] = frozenset()) -> int:
    """Byte totali dei *.md, esclusi riferito.md e i file in skip."""
    return sum(
        file.stat().st_size
        for file in memory_dir.rglob("*.md")
        if file.is_file() and file.name != RIFERITO_NAME and file not in skip
    )


def prune_backups(opts: Opzioni) -> None:
    """Elimina le cartelle-giorno di backup piu' vecchie di BACKUP_KEEP_DAYS."""
    root = opts.backup_root
    if not root.is_dir():
        return
    limite = opts.now.date() - timedelta(days=BACKUP_KEEP_DAYS)
    for cartella in root.iterdir():
        try:
            giorno = datetime.strptime(cartella.name, "%Y%m%d").date()
        except ValueError:
            continue
        if cartella.is_dir() and giorno < limite:
            shutil.rmtree(cartella)


def make_backup(memory_dir: Path, agent: str, opts: Opzioni) -> Path:
    """Archivia la memoria in backup-memoria/<YYYYMMDD>/<uuid>.tar.gz."""
    day_dir = opts.backup_root / opts.now.strftime("%Y%m%d")
    day_dir.mkdir(parents=True, exist_ok=True)
    target = day_dir / f"{agent}.tar.gz"
    with tarfile.open(target, "w:gz") as archive:
        archive.add(memory_dir, arcname=MEMORY_DIR_NAME)
    return target


def restore_backup(memory_dir: Path, backup: Path) -> None:
    """Sostituisce la cartella memoria con il contenuto del backup."""
    shutil.rmtree(memory_dir)
    with tarfile.open(backup, "r:gz") as archive:
        archive.extractall(memory_dir.parent, filter="data")


def run_llm(memory_dir: Path, opts: Opzioni) -> int | None:
    """Lancia Claude haiku nella cartella memoria; None se timeout."""
    comando = [
        opts.claude,
        "-p", PROMPT,
        "--model", LLM_MODEL,
        "--permission-mode", "acceptEdits",
        "--allowedTools", LLM_TOOLS,
        "--max-turns", str(LLM_MAX_TURNS),
    ]
    env = {**os.environ, "CLAUDE_CONFIG_DIR": str(CLAUDE_CONFIG_DIR)}
    try:
        esito = subprocess.run(
            comando,
            cwd=memory_dir,
            env=env,
            timeout=LLM_TIMEOUT_S,
            capture_output=True,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return None
    return esito.returncode


def safety_ok(memory_dir: Path, prima_bytes: int) -> bool:
    """MEMORY.md presente e md >= SAFETY_MIN_RATIO del valore precedente."""
    return (memory_dir / INDEX_NAME).is_file() and md_bytes(
        memory_dir
    ) >= SAFETY_MIN_RATIO * prima_bytes


def consolida(memory_dir: Path, agent: str, opts: Opzioni) -> str:
    """Backup, consolidamento LLM, controllo di sicurezza; restituisce l'esito."""
    backup = make_backup(memory_dir, agent, opts)
    prima_bytes = md_bytes(memory_dir)
    rc = run_llm(memory_dir, opts)
    if not safety_ok(memory_dir, prima_bytes):
        restore_backup(memory_dir, backup)
        return "ripristinato"
    if rc is None:
        return "timeout"
    return "ok" if rc == 0 else f"errore_llm_rc={rc}"


def process_agent(agent_dir: Path, opts: Opzioni) -> dict | None:
    """Pulizia deterministica e, se dovuto, consolidamento per un agente."""
    memory_dir = agent_dir / MEMORY_DIR_NAME
    if not memory_dir.is_dir():
        return None
    kb_prima = md_bytes(memory_dir)
    chiusi = progressi_chiusi(memory_dir)
    if not opts.dry:
        for file in chiusi:
            file.unlink()
    rimossi = frozenset(chiusi)
    recente = last_mtime(memory_dir) >= opts.now.timestamp() - RECENT_WINDOW_S
    serve_llm = (opts.forza or recente) and md_bytes(memory_dir, rimossi) > opts.soglia_bytes
    esito = "ok"
    if opts.dry:
        esito = "dry-run"
    elif serve_llm:
        esito = consolida(memory_dir, agent_dir.name, opts)
    return {
        "ts": opts.now.isoformat(timespec="seconds"),
        "agent": agent_dir.name,
        "progressi_cancellati": len(chiusi),
        "kb_prima": round(kb_prima / KB_BYTES, 1),
        "kb_dopo": round(md_bytes(memory_dir, rimossi) / KB_BYTES, 1),
        "llm": serve_llm,
        "esito": esito,
    }


def select_agents(radice: Path, agente: str | None, max_agenti: int) -> list[Path]:
    """Agenti con memoria dal piu' recente; con --agente solo quello."""
    if agente:
        return [radice / agente]
    candidati = [d for d in radice.iterdir() if (d / MEMORY_DIR_NAME).is_dir()]
    candidati.sort(key=lambda d: last_mtime(d / MEMORY_DIR_NAME), reverse=True)
    return candidati[:max_agenti]


def append_log(record: dict, log_file: Path) -> None:
    """Accoda una riga JSON al log, creando le cartelle mancanti."""
    log_file.parent.mkdir(parents=True, exist_ok=True)
    with log_file.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=False) + "\n")


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    """Legge le opzioni da riga di comando."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dry-run", action="store_true", help="mostra senza cancellare, senza LLM, senza backup")
    parser.add_argument("--agente", help="solo questo UUID (ignora la regola delle 24 h)")
    parser.add_argument("--soglia-kb", type=int, default=DEFAULT_SOGLIA_KB, help="soglia KB per il consolidamento")
    parser.add_argument("--max-agenti", type=int, default=DEFAULT_MAX_AGENTI, help="massimo agenti per run")
    parser.add_argument("--radice", type=Path, default=AGENTS_ROOT, help=argparse.SUPPRESS)
    parser.add_argument("--stato", type=Path, default=STATO_ROOT, help=argparse.SUPPRESS)
    return parser.parse_args(argv)


def check_args(args: argparse.Namespace) -> str | None:
    """Errore di validazione degli argomenti, None se validi."""
    if args.agente and not UUID_NAME.fullmatch(args.agente):
        return f"UUID non valido: {args.agente}"
    if args.agente and not (args.radice / args.agente / MEMORY_DIR_NAME).is_dir():
        return f"memoria non trovata per {args.agente}"
    if shutil.which("claude") is None and not args.dry_run:
        return "claude non trovato nel PATH"
    return None


def build_opzioni(args: argparse.Namespace) -> Opzioni:
    """Costruisce i parametri di esecuzione dagli argomenti CLI."""
    return Opzioni(
        dry=args.dry_run,
        forza=args.agente is not None,
        soglia_bytes=args.soglia_kb * KB_BYTES,
        claude=shutil.which("claude"),
        stato=args.stato,
        now=datetime.now(),
    )


def run_agents(args: argparse.Namespace, opts: Opzioni) -> None:
    """Esegue il sogno su ciascun agente selezionato e scrive i record."""
    if not opts.dry:
        prune_backups(opts)
    for agent_dir in select_agents(args.radice, args.agente, args.max_agenti):
        record = process_agent(agent_dir, opts)
        if record is None:
            continue
        if opts.dry:
            print(json.dumps(record, ensure_ascii=False))
        else:
            append_log(record, opts.log_file)


def main(argv: list[str] | None = None) -> int:
    """Punto d'ingresso CLI."""
    args = parse_args(argv)
    errore = check_args(args)
    if errore:
        print(errore, file=sys.stderr)
        return 2
    run_agents(args, build_opzioni(args))
    return 0


if __name__ == "__main__":
    sys.exit(main())
