#!/usr/bin/env python3
"""Patch idempotente 'tetto-rimbalzi' per Paperclip (ferma i cicli di risvegli automatici sulla stessa coppia agente+ticket).
Target: services/heartbeat/queue.js, DOPO il blocco pk-filtro-risvegli (ancora '// pk-filtro-risvegli:fine') + helper pk-tetto-rimbalzi.js nella stessa cartella.
Flag env PK_WAKE_TETTO = 0 (spento) | ombra (solo log) | 1 (scarta). Soglia PK_WAKE_TETTO_MAX (default 8) su finestra di 1 h.
Log: ~/.local/state/pk/tetto-rimbalzi.jsonl. Backup: queue.js.bak-tetto.
Uso: python3 -I tetto-rimbalzi.py (--verifica | --applica | --ripristina) [--target PATH_queue.js]
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

TARGET = Path.home() / ".paperclip/cli/current/node_modules/@paperclipai/server/dist/services/heartbeat/queue.js"
NODE_FALLBACK = "/home/mrxxx/.local/share/node24/node_modules/node/bin/node"
MARKER = "pk-tetto-rimbalzi:inizio"
BACKUP_SUFFIX = ".bak-tetto"
HELPER_NAME = "pk-tetto-rimbalzi.js"
ANCHOR = "            // pk-filtro-risvegli:fine"
IMPORT_RE = re.compile(r'^import \{[^\n]*\} from "\./pk-filtro-risvegli\.js";\r?$', re.M)
IMPORT_BLOCK = 'import { pkTettoModo, pkTettoMax, pkDecidiTetto, pkScartaSeModo, pkRegistraTetto, pkTettoGiaScartato, pkTettoSegnaScartato, PK_TETTO_FINESTRA_MS } from "./pk-tetto-rimbalzi.js";'
REQUIRED_IDENTIFIERS = ["db", "and", "eq", "ne", "gte", "sql", "agentWakeupRequests", "heartbeatRuns", "issues", "cancelRunInternal", "setWakeupStatus", "deferredCancellations", "logger"]

BLOCK = r"""            // pk-tetto-rimbalzi:inizio — ferma i cicli: per la stessa coppia (agente, ticket) con >= PK_WAKE_TETTO_MAX run automatici nell'ultima ora, i nuovi risvegli automatici di eventi non di persona sono scartati (PK_WAKE_TETTO=ombra solo registra, =1 scarta)
            const pkTettoModoAttivo = pkTettoModo();
            if (pkTettoModoAttivo !== "0") {
                const pkTettoDaScartare = new Set();
                for (const pkRun of queuedRuns) {
                    try {
                        if (pkRun.invocationSource !== "automation" || !pkRun.wakeupRequestId)
                            continue;
                        const [pkWake] = await db.select({ reason: agentWakeupRequests.reason, actor: agentWakeupRequests.requestedByActorType, payload: agentWakeupRequests.payload }).from(agentWakeupRequests).where(eq(agentWakeupRequests.id, pkRun.wakeupRequestId)).limit(1);
                        const pkIssueId = pkWake?.payload?.issueId ?? pkRun.contextSnapshot?.issueId ?? null;
                        if (!pkWake || !pkIssueId)
                            continue;
                        const pkFinestra = new Date(Date.now() - PK_TETTO_FINESTRA_MS);
                        const [pkConta] = await db.select({ n: sql `count(*)::int` }).from(heartbeatRuns).where(and(eq(heartbeatRuns.agentId, pkRun.agentId), eq(heartbeatRuns.issueId, pkIssueId), eq(heartbeatRuns.invocationSource, "automation"), ne(heartbeatRuns.id, pkRun.id), gte(heartbeatRuns.createdAt, pkFinestra), sql `${heartbeatRuns.startedAt} is not null`));
                        const pkConteggio = Number(pkConta?.n ?? 0);
                        const pkSoglia = pkTettoMax();
                        const pkEsito = pkDecidiTetto({ agentId: pkRun.agentId, issueId: pkIssueId, reason: pkWake.reason, actor: pkWake.actor, invocationSource: pkRun.invocationSource, conteggio: pkConteggio, soglia: pkSoglia });
                        if (!pkEsito.scarta)
                            continue;
                        const pkScarta = pkScartaSeModo(pkTettoModoAttivo, pkEsito);
                        await pkRegistraTetto({ modo: pkTettoModoAttivo, agentId: pkRun.agentId, issueId: pkIssueId, reason: pkWake.reason, runId: pkRun.id, conteggio: pkConteggio, soglia: pkSoglia, scartato: pkScarta });
                        if (!pkScarta)
                            continue;
                        pkTettoDaScartare.add(pkRun.id);
                        if (!pkTettoGiaScartato(pkRun.id)) {
                            pkTettoSegnaScartato(pkRun.id);
                            deferredCancellations.push(async () => {
                                await cancelRunInternal(pkRun.id, "pk-tetto-rimbalzi: troppi rimbalzi", { errorCode: "pk_tetto_rimbalzi", resultJson: { cancelledByActorType: "board" }, suppressImmediateRecovery: true });
                                await setWakeupStatus(pkRun.wakeupRequestId, "skipped", { finishedAt: new Date(), error: "pk-tetto-rimbalzi: troppi rimbalzi" });
                            });
                        }
                    }
                    catch (pkErr) {
                        logger.warn({ err: pkErr, runId: pkRun.id }, "pk-tetto-rimbalzi: errore, risveglio lasciato passare");
                    }
                }
                for (let pkIndex = queuedRuns.length - 1; pkIndex >= 0; pkIndex--) {
                    if (pkTettoDaScartare.has(queuedRuns[pkIndex].id))
                        queuedRuns.splice(pkIndex, 1);
                }
                if (queuedRuns.length === 0)
                    return [];
            }
            // pk-tetto-rimbalzi:fine"""

HELPER = r"""// pk-tetto-rimbalzi (patch tetto-rimbalzi.py): logica pura del tetto, nessun accesso al DB.
import { appendFile, mkdir } from "node:fs/promises";
import { homedir } from "node:os";
import path from "node:path";

export const PK_TETTO_MAX_DEFAULT = 8;
// Finestra di conteggio dei run automatici della stessa coppia agente+ticket.
export const PK_TETTO_FINESTRA_MS = 3600000;
// Eventi di una persona: mai soggetti al tetto.
export const PK_TETTO_REASON_PERSONA = new Set(["assignment", "on_demand", "timer", "issue_assigned", "issue_commented", "issue_reopened_via_comment"]);
// Margine anti-doppia-cancellazione: un run gia' marcato non viene riaccodato per 60 s.
export const PK_TETTO_GIA_SCARTATI_MS = 60000;
export const PK_TETTO_REGISTRO_MAX_VOCI = 5000;
export const PK_TETTO_LOG = path.join(homedir(), ".local/state/pk/tetto-rimbalzi.jsonl");

export function pkTettoModo() {
    const raw = (process.env.PK_WAKE_TETTO ?? "0").trim();
    return raw === "1" || raw === "ombra" ? raw : "0";
}

export function pkTettoMax() {
    const raw = Number(process.env.PK_WAKE_TETTO_MAX ?? PK_TETTO_MAX_DEFAULT);
    return Number.isInteger(raw) && raw > 0 ? raw : PK_TETTO_MAX_DEFAULT;
}

export function pkDecidiTetto(fatti) {
    try {
        if (fatti.invocationSource !== "automation")
            return { scarta: false, motivo: "non automation" };
        if (fatti.actor === "user")
            return { scarta: false, motivo: "richiesta utente" };
        if (!fatti.agentId || !fatti.issueId)
            return { scarta: false, motivo: "senza agente o issue" };
        if (PK_TETTO_REASON_PERSONA.has(fatti.reason))
            return { scarta: false, motivo: "reason di persona" };
        const conteggio = Number(fatti.conteggio);
        const soglia = Number(fatti.soglia);
        if (!Number.isFinite(conteggio) || !Number.isFinite(soglia))
            return { scarta: false, motivo: "dato non valido" };
        if (conteggio >= soglia)
            return { scarta: true, motivo: "tetto rimbalzi raggiunto" };
        return { scarta: false, motivo: "sotto soglia" };
    }
    catch {
        return { scarta: false, motivo: "errore: fail-open" };
    }
}

export function pkScartaSeModo(modo, esito) {
    return modo === "1" && esito.scarta === true;
}

const pkTettoScartati = new Map();
export function pkTettoGiaScartato(runId, adesso = Date.now()) {
    for (const [id, ts] of pkTettoScartati) {
        if (adesso - ts <= PK_TETTO_GIA_SCARTATI_MS)
            break;
        pkTettoScartati.delete(id);
    }
    return pkTettoScartati.has(runId);
}

export function pkTettoSegnaScartato(runId, adesso = Date.now()) {
    pkTettoScartati.delete(runId);
    pkTettoScartati.set(runId, adesso);
}

// Ultima decisione registrata per runId: la stessa decisione ripetuta a ogni giro non si riscrive.
const pkUltimaDecisionePerRun = new Map();
function pkMemorizzaDecisione(runId, firma) {
    pkUltimaDecisionePerRun.delete(runId);
    pkUltimaDecisionePerRun.set(runId, firma);
    while (pkUltimaDecisionePerRun.size > PK_TETTO_REGISTRO_MAX_VOCI) {
        pkUltimaDecisionePerRun.delete(pkUltimaDecisionePerRun.keys().next().value);
    }
}

export async function pkRegistraTetto(record) {
    try {
        const firma = JSON.stringify([record.conteggio, record.scartato]);
        if (pkUltimaDecisionePerRun.get(record.runId) === firma)
            return;
        await mkdir(path.dirname(PK_TETTO_LOG), { recursive: true });
        await appendFile(PK_TETTO_LOG, JSON.stringify({ at: new Date().toISOString(), modo: record.modo, agentId: record.agentId, issueId: record.issueId, reason: record.reason, runId: record.runId, conteggio: record.conteggio, soglia: record.soglia, scartato: record.scartato }) + "\n");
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


def write_atomic_plain(path: Path, text: str) -> None:
    """Scrive un file nuovo senza copiare il mode."""
    with open(path, "w", encoding="utf-8", newline="") as handle:
        handle.write(text)


def node_ok(path: Path) -> bool:
    """node --check con argomenti in lista (nessuna shell)."""
    node = shutil.which("node") or NODE_FALLBACK
    result = subprocess.run([node, "--check", str(path)], capture_output=True, text=True, timeout=60, check=False)
    if result.returncode != 0:
        print(f"ERRORE node --check: {result.stderr.strip()[-500:]}")
    return result.returncode == 0


def build_text(text: str) -> str:
    """Testo di queue.js con import tetto e blocco tetto inseriti dopo il blocco filtro."""
    with_import = IMPORT_RE.sub(lambda match: match.group(0) + "\n" + IMPORT_BLOCK, text, count=1)
    return with_import.replace(ANCHOR, ANCHOR + "\n" + BLOCK, 1)


def missing_identifiers(text: str) -> list[str]:
    """Identificatori usati dal blocco che non compaiono nel file."""
    return [name for name in REQUIRED_IDENTIFIERS if not re.search(r"\b" + name + r"\b", text)]


def verifica(path: Path) -> int:
    """Nessuna scrittura su target: controlla ancore, identificatori e sintassi su una copia temporanea."""
    text = read_text(path)
    if MARKER in text:
        print("gia' applicata")
        return 0
    problems = []
    if text.count(ANCHOR) != 1:
        problems.append(f"ancora blocco filtro presente {text.count(ANCHOR)} volte (atteso 1; applicare prima filtro-risvegli.py)")
    import_hits = len(IMPORT_RE.findall(text))
    if import_hits != 1:
        problems.append(f"ancora import filtro presente {import_hits} volte (atteso 1)")
    absent = missing_identifiers(text)
    if absent:
        problems.append(f"identificatori assenti nel file: {absent}")
    if problems:
        print("ERRORE verifica: " + "; ".join(problems))
        return 1
    with tempfile.TemporaryDirectory(prefix="pk-tetto-") as tmpdir:
        tmp_file = Path(tmpdir) / "queue.js"
        write_atomic_plain(tmp_file, build_text(text))
        if not node_ok(tmp_file):
            return 1
    print("verifica OK: ancore uniche, identificatori presenti, node --check OK su copia")
    return 0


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
        print("uso: tetto-rimbalzi.py (--verifica | --applica | --ripristina) [--target PATH_queue.js]")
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
