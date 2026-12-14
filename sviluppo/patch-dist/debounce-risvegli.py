#!/usr/bin/env python3
"""Patch idempotente 'debounce-risvegli' per Paperclip (batch dei risvegli).
Paperclip conta i run "queued" come esecuzione attiva del ticket (wake-queue/adapters/
postgres.js, issue_execution_same_name): i risvegli dello stesso ticket si uniscono al run in attesa.
Dopo un aggiornamento di Paperclip rilanciare. Riavvio: `systemctl --user restart paperclipai`, solo senza run attivi.
Uso: python3 -I debounce-risvegli.py [--file PATH] [--check | --ripristina]
"""
import os
import shutil
import subprocess
import sys
from pathlib import Path
TARGET = Path.home() / ".paperclip/cli/current/node_modules/@paperclipai/server/dist/services/heartbeat/queue.js"
NODE_FALLBACK = "/home/mrxxx/.local/share/node24/node_modules/node/bin/node"
MARKER = "pk-debounce-risvegli:inizio"
BACKUP_SUFFIX = ".bak-debounce"
ANCHOR = r"""                .where(and(eq(heartbeatRuns.agentId, agentId), eq(heartbeatRuns.status, "queued"), cutoff ? gte(heartbeatRuns.createdAt, cutoff) : undefined))
                .orderBy(asc(heartbeatRuns.createdAt));
            if (queuedRuns.length === 0)
                return [];"""

BLOCK = r"""            // pk-debounce-risvegli:inizio — run automatici di agenti/sistema aspettano PK_WAKE_DEBOUNCE_MS: i risvegli dello stesso ticket si uniscono al run in coda
            const pkDebounceMs = Number(process.env.PK_WAKE_DEBOUNCE_MS ?? 90000);
            // 14/12/2026 audit token: i risvegli «lenti» (blocchi risolti, figli completati, riparazioni) aspettano di più, così più eventi diventano un run
            const pkLentoMs = Number(process.env.PK_WAKE_DEBOUNCE_LENTO_MS ?? 300000);
            const pkLenti = new Set(["issue_blockers_resolved", "issue_children_completed", "issue_disposition_repair"]);
            if (pkDebounceMs > 0) {
                const pkNow = Date.now();
                const pkYoung = queuedRuns.filter((run) => !run.startedAt && !run.retryOfRunId && run.invocationSource === "automation" && run.wakeupRequestId && pkNow - new Date(run.createdAt).getTime() < Math.max(pkDebounceMs, pkLentoMs));
                if (pkYoung.length > 0) {
                    const pkWakes = new Map((await db.select({ id: agentWakeupRequests.id, actor: agentWakeupRequests.requestedByActorType, reason: agentWakeupRequests.reason }).from(agentWakeupRequests).where(inArray(agentWakeupRequests.id, pkYoung.map((run) => run.wakeupRequestId)))).map((row) => [row.id, row]));
                    const pkHold = new Set(pkYoung.filter((run) => { const pkWake = pkWakes.get(run.wakeupRequestId); if (pkWake?.actor === "user") return false; return pkNow - new Date(run.createdAt).getTime() < (pkLenti.has(pkWake?.reason) ? pkLentoMs : pkDebounceMs); }).map((run) => run.id));
                    for (let pkIndex = queuedRuns.length - 1; pkIndex >= 0; pkIndex--) {
                        if (pkHold.has(queuedRuns[pkIndex].id))
                            queuedRuns.splice(pkIndex, 1);
                    }
                    if (queuedRuns.length === 0)
                        return [];
                }
            }
            // pk-debounce-risvegli:fine"""


def read_text(path: Path) -> str:
    """Legge senza normalizzare i newline (preserva CRLF)."""
    with open(path, encoding="utf-8", newline="") as handle:
        return handle.read()


def write_atomic(path: Path, text: str) -> None:
    """Scrittura via file temporaneo + os.replace, mode preservato."""
    tmp = path.with_name(path.name + ".tmp-pk")
    with open(tmp, "w", encoding="utf-8", newline="") as handle:
        handle.write(text)
    shutil.copymode(path, tmp)
    os.replace(tmp, path)


def node_ok(path: Path) -> bool:
    """node --check con argomenti in lista (nessuna shell)."""
    node = shutil.which("node") or NODE_FALLBACK
    result = subprocess.run([node, "--check", str(path)], capture_output=True, text=True, timeout=60, check=False)
    if result.returncode != 0:
        print(f"ERRORE node --check: {result.stderr.strip()[-500:]}")
    return result.returncode == 0


def applica(path: Path) -> int:
    """Backup, scrittura atomica, node --check, rollback se fallisce."""
    text = read_text(path)
    if MARKER in text:
        print("gia' applicata")
        return 0
    if text.count(ANCHOR) != 1:
        print(f"ERRORE: ancora presente {text.count(ANCHOR)} volte (atteso 1). Nessuna scrittura.")
        return 1
    backup = path.with_name(path.name + BACKUP_SUFFIX)
    if not backup.exists():
        shutil.copy2(path, backup)
        print(f"backup creato: {backup}")
    write_atomic(path, text.replace(ANCHOR, ANCHOR + "\n" + BLOCK, 1))
    if not node_ok(path):
        write_atomic(path, text)
        print("ROLLBACK: file riportato allo stato precedente")
        return 1
    print("applicata: node --check OK")
    return 0


def main(argv: list[str]) -> int:
    """Argomenti CLI: --file, --check, --ripristina; default applica."""
    args = argv[1:]
    path = TARGET
    if "--file" in args:
        idx = args.index("--file")
        path = Path(args[idx + 1])
        del args[idx:idx + 2]
    if any(arg not in ("--check", "--ripristina") for arg in args):
        print(f"ERRORE: argomento sconosciuto: {args}")
        return 2
    backup = path.with_name(path.name + BACKUP_SUFFIX)
    try:
        if "--ripristina" in args:
            if not backup.exists():
                print(f"ERRORE: backup assente: {backup}")
                return 1
            write_atomic(path, read_text(backup))
            print(f"ripristinato da: {backup}")
            return 0
        if "--check" in args:
            text = read_text(path)
            state = "applicata" if MARKER in text else "non applicata" if text.count(ANCHOR) == 1 else "ancora mancante"
            print(state)
            return 0 if state == "applicata" else 1
        return applica(path)
    except OSError as error:
        print(f"ERRORE: operazione fallita: {error}")
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
