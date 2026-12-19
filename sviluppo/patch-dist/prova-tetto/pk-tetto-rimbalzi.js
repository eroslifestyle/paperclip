// pk-tetto-rimbalzi (patch tetto-rimbalzi.py): logica pura del tetto, nessun accesso al DB.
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
