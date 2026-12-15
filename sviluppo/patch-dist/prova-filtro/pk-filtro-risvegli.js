// pk-filtro-risvegli (patch filtro-risvegli.py): logica pura del filtro, nessun accesso al DB.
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

export async function pkRegistraFiltro(record) {
    try {
        await mkdir(path.dirname(PK_FILTRO_LOG), { recursive: true });
        await appendFile(PK_FILTRO_LOG, JSON.stringify({ at: new Date().toISOString(), ...record }) + "\n");
    }
    catch {
        // fail-open: un errore di log non blocca il dispatch
    }
}
