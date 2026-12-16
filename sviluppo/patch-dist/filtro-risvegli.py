#!/usr/bin/env python3
"""Patch idempotente 'filtro-risvegli' per Paperclip (scarta i risvegli automatici senza novità).
Target: services/heartbeat/queue.js (blocco dopo l'ancora di runQueuedDispatchPass) + helper nuovo
pk-filtro-risvegli.js nella stessa cartella. Flag env PK_WAKE_FILTRO = 0 (spento) | ombra | 1 (scarta).
Log: ~/.local/state/pk/filtro-risvegli.jsonl. Backup: queue.js.bak-filtro.
Uso: python3 -I filtro-risvegli.py (--verifica | --applica | --ripristina) [--target PATH_queue.js]
"""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

TARGET = Path.home() / ".paperclip/cli/current/node_modules/@paperclipai/server/dist/services/heartbeat/queue.js"
NODE_FALLBACK = "/home/mrxxx/.local/share/node24/node_modules/node/bin/node"
MARKER = "pk-filtro-risvegli:inizio"
BACKUP_SUFFIX = ".bak-filtro"
HELPER_NAME = "pk-filtro-risvegli.js"
ANCHOR = r"""            forgetSettledClaimBackoffs(agentId, queuedRuns);
            if (queuedRuns.length === 0)
                return [];"""
IMPORT_ANCHOR = 'import { verifyBlockerStallWake } from "../recovery/blocker-stall-wakeups.js";'
IMPORT_BLOCK = IMPORT_ANCHOR + '\nimport { pkFiltroModo, pkFiltroReasons, pkDecidiFiltro, pkRegistraFiltro } from "./pk-filtro-risvegli.js";'
REQUIRED_IDENTIFIERS = ["agentWakeupRequests", "heartbeatRuns", "issueComments", "issues", "cancelRunInternal", "setWakeupStatus", "deferredCancellations", "logger"]

BLOCK = r"""            // pk-filtro-risvegli:inizio — scarta i risvegli automatici di un agente su un ticket se non è cambiato nulla dall'ultimo run concluso dello stesso agente su quel ticket (PK_WAKE_FILTRO=ombra solo registra, =1 scarta)
            const pkFiltroModoAttivo = pkFiltroModo();
            if (pkFiltroModoAttivo !== "0") {
                const pkFiltroReasonSet = pkFiltroReasons();
                const pkDaScartare = new Set();
                for (const pkRun of queuedRuns) {
                    try {
                        if (pkRun.invocationSource !== "automation" || !pkRun.wakeupRequestId)
                            continue;
                        const [pkWake] = await db.select({ reason: agentWakeupRequests.reason, actor: agentWakeupRequests.requestedByActorType, payload: agentWakeupRequests.payload }).from(agentWakeupRequests).where(eq(agentWakeupRequests.id, pkRun.wakeupRequestId)).limit(1);
                        const pkIssueId = pkWake?.payload?.issueId ?? pkRun.contextSnapshot?.issueId ?? null;
                        if (!pkWake || !pkIssueId || !pkFiltroReasonSet.has(pkWake.reason))
                            continue;
                        const [pkUltimo] = await db.select({ finishedAt: heartbeatRuns.finishedAt }).from(heartbeatRuns).where(and(eq(heartbeatRuns.agentId, pkRun.agentId), eq(heartbeatRuns.issueId, pkIssueId), ne(heartbeatRuns.id, pkRun.id), inArray(heartbeatRuns.status, ["succeeded", "failed", "cancelled", "interrupted", "timed_out"]), sql `${heartbeatRuns.finishedAt} is not null`)).orderBy(desc(heartbeatRuns.finishedAt)).limit(1);
                        const pkUltimoFinito = pkUltimo?.finishedAt ?? null;
                        let pkCommentiNuovi = 0;
                        let pkTicketAt = null;
                        if (pkUltimoFinito) {
                            const [pkCom] = await db.select({ n: sql `count(*)::int` }).from(issueComments).where(and(eq(issueComments.issueId, pkIssueId), gt(issueComments.createdAt, pkUltimoFinito), isNull(issueComments.deletedAt)));
                            pkCommentiNuovi = Number(pkCom?.n ?? 0);
                            const [pkIss] = await db.select({ updatedAt: issues.updatedAt }).from(issues).where(eq(issues.id, pkIssueId)).limit(1);
                            pkTicketAt = pkIss?.updatedAt ?? null;
                        }
                        const pkEsito = pkDecidiFiltro({ reason: pkWake.reason, reasons: pkFiltroReasonSet, actor: pkWake.actor, invocationSource: pkRun.invocationSource, issueId: pkIssueId, ultimoRunFinito: pkUltimoFinito, commentiNuovi: pkCommentiNuovi, ticketAggiornatoAt: pkTicketAt });
                        if (!pkEsito.scarta)
                            continue;
                        await pkRegistraFiltro({ modo: pkFiltroModoAttivo, agentId: pkRun.agentId, issueId: pkIssueId, reason: pkWake.reason, runId: pkRun.id, ultimoRunFinito: pkUltimoFinito ? new Date(pkUltimoFinito).toISOString() : null, motivo: pkEsito.motivo, scartato: pkFiltroModoAttivo === "1" });
                        if (pkFiltroModoAttivo === "1") {
                            pkDaScartare.add(pkRun.id);
                            deferredCancellations.push(async () => {
                                await cancelRunInternal(pkRun.id, "pk-filtro: nessuna novità", { errorCode: "pk_filtro_nessuna_novita" });
                                await setWakeupStatus(pkRun.wakeupRequestId, "skipped", { finishedAt: new Date(), error: "pk-filtro: nessuna novità" });
                            });
                        }
                    }
                    catch (pkErr) {
                        logger.warn({ err: pkErr, runId: pkRun.id }, "pk-filtro-risvegli: errore, risveglio lasciato passare");
                    }
                }
                for (let pkIndex = queuedRuns.length - 1; pkIndex >= 0; pkIndex--) {
                    if (pkDaScartare.has(queuedRuns[pkIndex].id))
                        queuedRuns.splice(pkIndex, 1);
                }
                if (queuedRuns.length === 0)
                    return [];
            }
            // pk-filtro-risvegli:fine"""

HELPER = r"""// pk-filtro-risvegli (patch filtro-risvegli.py): logica pura del filtro, nessun accesso al DB.
import { appendFile, mkdir } from "node:fs/promises";
import { homedir } from "node:os";
import path from "node:path";

export const PK_FILTRO_REASON_DEFAULT = ["issue_disposition_repair", "issue_execution_same_name", "issue_monitor_due", "issue_blocker_stalled", "issue_continuation_needed"];
// Reason che non vengono mai filtrati, anche se messi in PK_WAKE_FILTRO_REASON.
const PK_FILTRO_MAI = new Set(["issue_commented", "issue_reopened_via_comment", "issue_blockers_resolved", "issue_children_completed", "assignment", "on_demand", "timer", "transient_failure_retry"]);
// Margine: un update del ticket entro questi ms dalla fine del run e' attribuito al run stesso.
export const PK_FILTRO_GRAZIA_MS = 10000;
export const PK_FILTRO_LOG = path.join(homedir(), ".local/state/pk/filtro-risvegli.jsonl");

export function pkFiltroModo() {
    const raw = (process.env.PK_WAKE_FILTRO ?? "0").trim();
    return raw === "1" || raw === "ombra" ? raw : "0";
}

export function pkFiltroReasons() {
    const raw = process.env.PK_WAKE_FILTRO_REASON;
    const list = raw ? raw.split(",").map((item) => item.trim()).filter(Boolean) : PK_FILTRO_REASON_DEFAULT;
    return new Set(list);
}

export function pkDecidiFiltro(fatti) {
    if (fatti.invocationSource !== "automation")
        return { scarta: false, motivo: "non automation" };
    if (fatti.actor === "user")
        return { scarta: false, motivo: "richiesta utente" };
    if (!fatti.issueId)
        return { scarta: false, motivo: "senza issue" };
    if (PK_FILTRO_MAI.has(fatti.reason) || !fatti.reasons.has(fatti.reason))
        return { scarta: false, motivo: "reason fuori lista" };
    if (!fatti.ultimoRunFinito)
        return { scarta: false, motivo: "nessun run concluso su questo ticket" };
    if (fatti.commentiNuovi > 0)
        return { scarta: false, motivo: "commenti nuovi dopo l'ultimo run" };
    const fineMs = new Date(fatti.ultimoRunFinito).getTime();
    if (fatti.ticketAggiornatoAt && new Date(fatti.ticketAggiornatoAt).getTime() > fineMs + PK_FILTRO_GRAZIA_MS)
        return { scarta: false, motivo: "ticket aggiornato dopo l'ultimo run" };
    return { scarta: true, motivo: "nessuna novità dall'ultimo run concluso" };
}

// Ultima decisione registrata per runId: la stessa decisione ripetuta a ogni giro di valutazione non si riscrive.
// Tetto: oltre PK_FILTRO_REGISTRO_MAX_VOCI si eliminano le voci piu' vecchie (ordine di inserimento della Map).
export const PK_FILTRO_REGISTRO_MAX_VOCI = 5000;
const pkUltimaDecisionePerRun = new Map();
function pkMemorizzaDecisione(runId, firma) {
    pkUltimaDecisionePerRun.delete(runId);
    pkUltimaDecisionePerRun.set(runId, firma);
    while (pkUltimaDecisionePerRun.size > PK_FILTRO_REGISTRO_MAX_VOCI) {
        pkUltimaDecisionePerRun.delete(pkUltimaDecisionePerRun.keys().next().value);
    }
}

export async function pkRegistraFiltro(record) {
    try {
        const firma = JSON.stringify([record.motivo, record.scartato]);
        if (pkUltimaDecisionePerRun.get(record.runId) === firma)
            return;
        await mkdir(path.dirname(PK_FILTRO_LOG), { recursive: true });
        await appendFile(PK_FILTRO_LOG, JSON.stringify({ at: new Date().toISOString(), ...record }) + "\n");
        pkMemorizzaDecisione(record.runId, firma);
    }
    catch {
        // fail-open: un errore di log non blocca il dispatch
    }
}
"""


def read_text(path: Path) -> str:
    """Legge senza normalizzare i newline (preserva CRLF)."""
    with open(path, encoding="utf-8", newline="") as handle:
        return handle.read()


def write_atomic(path: Path, text: str) -> None:
    """Scrittura via file temporaneo + os.replace, mode preservato."""
    tmp = path.with_name(path.name + ".tmp-pk")
    with open(tmp, "w", encoding="utf-8", newline="") as handle:
        handle.write(text)
    if path.exists():
        shutil.copymode(path, tmp)
    os.replace(tmp, path)


def node_ok(path: Path) -> bool:
    """node --check con argomenti in lista (nessuna shell)."""
    node = shutil.which("node") or NODE_FALLBACK
    result = subprocess.run([node, "--check", str(path)], capture_output=True, text=True, timeout=60, check=False)
    if result.returncode != 0:
        print(f"ERRORE node --check: {result.stderr.strip()[-500:]}")
    return result.returncode == 0


def build_text(text: str) -> str:
    """Testo di queue.js con import e blocco filtro inseriti."""
    with_import = text.replace(IMPORT_ANCHOR, IMPORT_BLOCK, 1)
    return with_import.replace(ANCHOR, ANCHOR + "\n" + BLOCK, 1)


def missing_identifiers(text: str) -> list[str]:
    """Identificatori usati dal blocco che non compaiono nel file."""
    import re
    return [name for name in REQUIRED_IDENTIFIERS if not re.search(r"\b" + name + r"\b", text)]


def verifica(path: Path) -> int:
    """Nessuna scrittura: controlla ancore, identificatori e sintassi su una copia temporanea."""
    text = read_text(path)
    if MARKER in text:
        print("gia' applicata")
        return 0
    problems = []
    if text.count(ANCHOR) != 1:
        problems.append(f"ancora blocco presente {text.count(ANCHOR)} volte (atteso 1)")
    if text.count(IMPORT_ANCHOR) != 1:
        problems.append(f"ancora import presente {text.count(IMPORT_ANCHOR)} volte (atteso 1)")
    absent = missing_identifiers(text)
    if absent:
        problems.append(f"identificatori assenti nel file: {absent}")
    if problems:
        print("ERRORE verifica: " + "; ".join(problems))
        return 1
    with tempfile.TemporaryDirectory(prefix="pk-filtro-") as tmpdir:
        tmp_file = Path(tmpdir) / "queue.js"
        write_atomic_plain(tmp_file, build_text(text))
        if not node_ok(tmp_file):
            return 1
    print("verifica OK: ancore uniche, identificatori presenti, node --check OK su copia")
    return 0


def write_atomic_plain(path: Path, text: str) -> None:
    """Scrive un file nuovo senza copiare il mode."""
    with open(path, "w", encoding="utf-8", newline="") as handle:
        handle.write(text)


def applica(path: Path) -> int:
    """Backup, helper, scrittura atomica di queue.js, node --check, rollback se fallisce."""
    text = read_text(path)
    if MARKER in text:
        print("gia' applicata")
        return 0
    if verifica(path) != 0:
        return 1
    helper = path.with_name(HELPER_NAME)
    helper_prev = read_text(helper) if helper.exists() else None
    backup = path.with_name(path.name + BACKUP_SUFFIX)
    if not backup.exists():
        shutil.copy2(path, backup)
        print(f"backup creato: {backup}")
    write_atomic(helper, HELPER)
    write_atomic(path, build_text(text))
    if not node_ok(path) or not node_ok(helper):
        write_atomic(path, text)
        if helper_prev is None:
            helper.unlink(missing_ok=True)
        else:
            write_atomic(helper, helper_prev)
        print("ROLLBACK: file riportati allo stato precedente")
        return 1
    print("applicata: node --check OK su queue.js e " + HELPER_NAME)
    return 0


def ripristina(path: Path) -> int:
    """Ripristina queue.js dal backup e rimuove l'helper."""
    backup = path.with_name(path.name + BACKUP_SUFFIX)
    if not backup.exists():
        print(f"ERRORE: backup assente: {backup}")
        return 1
    write_atomic(path, read_text(backup))
    path.with_name(HELPER_NAME).unlink(missing_ok=True)
    print(f"ripristinato da: {backup}")
    return 0


def main(argv: list[str]) -> int:
    """Argomenti CLI: --verifica | --applica | --ripristina, --target PATH (queue.js)."""
    args = argv[1:]
    path = TARGET
    if "--target" in args:
        idx = args.index("--target")
        path = Path(args[idx + 1])
        del args[idx:idx + 2]
    modes = [arg for arg in args if arg in ("--verifica", "--applica", "--ripristina")]
    if len(modes) != 1 or len(modes) != len(args):
        print("uso: filtro-risvegli.py (--verifica | --applica | --ripristina) [--target PATH_queue.js]")
        return 2
    try:
        if modes[0] == "--verifica":
            return verifica(path)
        if modes[0] == "--ripristina":
            return ripristina(path)
        return applica(path)
    except OSError as error:
        print(f"ERRORE: operazione fallita: {error}")
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
