#!/usr/bin/env python3
"""Controllo regole per l'esperimento istruzioni-corte-v1.

Per ogni coppia originale/corto:
(a) divieti: dalle righe con divieti assoluti (mai, sempre, vietato, non, obbligatorio)
    presenti in TUTTE le varianti del blocco, estrae i gettoni critici (percorsi,
    codice inline, KRE-N, «regola N») e verifica che siano nel corto. Le righe
    specifiche di una sola variante non sono controllate: restano nel dettaglio.
    Gli altri gettoni dell'originale assenti dal corto sono «spostati nel dettaglio»
    e vengono stampati per blocco.
(b) marcatori: prima riga non vuota uguale all'originale; se l'originale chiude con
    un marcatore HTML (<!-- ... -->), stesso marcatore finale nel corto.
(c) rimando: riga «Testo completo: `dettagli-comuni/<dir>.md`, nella stessa cartella
    di queste istruzioni. Leggilo prima di: ...» con il <dir> giusto; per il file
    comune: «Testo completo: `/home/mrxxx/.paperclip/CLAUDE.dettagli.md`. Leggilo
    prima di: ...».
(d) lunghezza: corto <= 1500 caratteri per 01-blocco-comune; altri blocchi <= 30%
    dell'originale più lungo; file comune <= 40% del proprio originale.

Stampa una tabella finale. Esce con 0 solo se divieti mancanti = 0, marcatori ok,
rimando ok e obiettivi di lunghezza rispettati.
"""
import glob
import os
import re
import sys

E = os.path.dirname(os.path.abspath(__file__))
DIR_01 = "01-blocco-comune"
LIMITE_01_CARATTERI = 1500
QUOTA_BLOCCHI_PCT = 30.0
QUOTA_FILE_COMUNE_PCT = 40.0
DETTAGLIO_FILE_COMUNE = "/home/mrxxx/.paperclip/CLAUDE.dettagli.md"

RE_PERCORSO = re.compile(r"[A-Za-z0-9_.~{}<>$-]*/[A-Za-z0-9_./<>{}$-]+")
RE_INLINE = re.compile(r"`([^`]+)`")
RE_NUMERO = re.compile(r"(?<![A-Za-z0-9_-])\d+(?:[.,]\d+)?(?![A-Za-z0-9_])")
RE_KRE = re.compile(r"KRE-\d+")
RE_REGOLA = re.compile(r"[Rr]egola \d+")
RE_PAROLE = re.compile(r"\b(mai|sempre|vietato|vietati|obbligatorio|obbligatoria|non)\b",
                       re.IGNORECASE)
RE_DIVIETO = re.compile(r"\b(mai|sempre|vietato|vietati|obbligatorio|obbligatoria|non)\b",
                        re.IGNORECASE)
RE_RIMANDO_BLOCCO = re.compile(
    r"^Testo completo: `(?P<target>[^`]+)`, nella stessa cartella di queste istruzioni\. "
    r"Leggilo prima di: .+\.$")
RE_RIMANDO_COMUNE = re.compile(
    r"^Testo completo: `(?P<target>[^`]+)`\. Leggilo prima di: .+\.$")


def gettoni(testo):
    """Tutti i gettoni dell'originale (per la lista degli spostati)."""
    trovati = set()
    trovati.update(m.group(0) for m in RE_PERCORSO.finditer(testo))
    trovati.update(m.group(1).strip() for m in RE_INLINE.finditer(testo))
    trovati.update(m.group(0) for m in RE_NUMERO.finditer(testo))
    trovati.update(m.group(0) for m in RE_KRE.finditer(testo))
    trovati.update(m.group(0) for m in RE_REGOLA.finditer(testo))
    trovati.update(m.group(0).lower() for m in RE_PAROLE.finditer(testo))
    return {g for g in trovati if len(g) >= 2}


def gettoni_critici(testo):
    """Percorsi, codice inline, KRE-N, «regola N» e parole di divieto."""
    trovati = set()
    trovati.update(m.group(0) for m in RE_PERCORSO.finditer(testo))
    trovati.update(m.group(1).strip() for m in RE_INLINE.finditer(testo))
    trovati.update(m.group(0) for m in RE_KRE.finditer(testo))
    trovati.update(m.group(0) for m in RE_REGOLA.finditer(testo))
    trovati.update(m.group(0).lower() for m in RE_PAROLE.finditer(testo))
    return {g for g in trovati if len(g) >= 2}


def leggi(percorso):
    with open(percorso, "rb") as f:
        return f.read().decode("utf-8")


def righe_non_vuote(testo):
    return [r.strip() for r in testo.splitlines() if r.strip()]


def gruppi_blocchi():
    """Per ogni cartella di blocco: (nome_dir, [percorsi originale-k], corto)."""
    base = os.path.join(E, "blocchi")
    for cartella in sorted(glob.glob(os.path.join(base, "*"))):
        if not os.path.isdir(cartella):
            continue
        originali = sorted(glob.glob(os.path.join(cartella, "originale-*.md")))
        if not originali:
            continue
        yield os.path.basename(cartella), originali, os.path.join(cartella, "corto.md")


def coppie():
    """Restituisce (etichetta, originale, corto, tipo, dir_dettaglio, linee_comuni)."""
    for nome_dir, originali, corto in gruppi_blocchi():
        letti = [leggi(p) for p in originali]
        comuni = set(righe_non_vuote(letti[0]))
        for testo in letti[1:]:
            comuni &= set(righe_non_vuote(testo))
        for percorso in originali:
            etichetta = f"{nome_dir}/{os.path.basename(percorso)[:-3]}"
            yield etichetta, percorso, corto, "blocco", nome_dir, comuni
    comune_orig = os.path.join(E, "file-comune", "originale.md")
    comune_corto = os.path.join(E, "file-comune", "corto.md")
    yield ("file-comune", comune_orig, comune_corto, "comune", None,
           set(righe_non_vuote(leggi(comune_orig))))


def marcatori_ok(orig, corto):
    ol = righe_non_vuote(orig)
    cl = righe_non_vuote(corto)
    if not ol or not cl or cl[0] != ol[0]:
        return False
    if ol[-1].startswith("<!--"):
        return cl[-1] == ol[-1]
    return True


def rimando_ok(corto, tipo, dir_dettaglio):
    righe = [r.strip() for r in corto.splitlines() if r.strip().startswith("Testo completo:")]
    if len(righe) != 1:
        return False
    if tipo == "comune":
        m = RE_RIMANDO_COMUNE.match(righe[0])
        return bool(m) and m.group("target") == DETTAGLIO_FILE_COMUNE
    m = RE_RIMANDO_BLOCCO.match(righe[0])
    return bool(m) and m.group("target") == f"dettagli-comuni/{dir_dettaglio}.md"


def divieti_mancanti(orig, corto, linee_comuni):
    """Gettoni critici delle righe di divieto comuni a tutte le varianti, assenti dal corto."""
    righe_divieto = [r.strip() for r in orig.splitlines()
                     if r.strip() in linee_comuni and RE_DIVIETO.search(r)]
    critici = gettoni_critici("\n".join(righe_divieto))
    corto_min = corto.lower()
    return sorted(g for g in critici if g.lower() not in corto_min)


def main():
    righe_tab = []
    tutti_ok = True
    orig_massimo = 0
    voci = list(coppie())
    for _, orig_p, _, _, _, _ in voci:
        orig_massimo = max(orig_massimo, len(leggi(orig_p)))

    for etichetta, orig_p, corto_p, tipo, dir_det, comuni in voci:
        orig = leggi(orig_p)
        corto = leggi(corto_p)
        mancanti = divieti_mancanti(orig, corto, comuni)
        spostati = sorted(gettoni(orig) - {g for g in gettoni(corto)}, key=lambda g: (-len(g), g))
        spostati = [g for g in spostati if g.lower() not in corto.lower()]
        marc = marcatori_ok(orig, corto)
        rimando = rimando_ok(corto, tipo, dir_det)
        co, cc = len(orig), len(corto)
        risparmio = 100.0 * (co - cc) / co if co else 0.0
        if tipo == "comune":
            limite = co * QUOTA_FILE_COMUNE_PCT / 100.0
        elif dir_det == DIR_01:
            limite = LIMITE_01_CARATTERI
        else:
            limite = orig_massimo * QUOTA_BLOCCHI_PCT / 100.0
        lunghezza_ok = cc <= limite
        ok = not mancanti and marc and rimando and lunghezza_ok
        tutti_ok = tutti_ok and ok
        righe_tab.append((etichetta, co, cc, risparmio, len(mancanti), marc, rimando,
                          lunghezza_ok, mancanti))
        print(f"{etichetta}: divieti mancanti {len(mancanti)}"
              + "".join(f"\n   - {g}" for g in mancanti))
        print(f"   spostati nel dettaglio ({len(spostati)}): " + " | ".join(spostati))
    print()
    print(f"{'blocco':<62} {'orig':>6} {'corto':>6} {'%risp':>7} {'divmanc':>7} "
          f"{'marc':>5} {'rimando':>8} {'lung':>5}")
    for etichetta, co, cc, rp, nm, marc, rim, lung, _ in righe_tab:
        print(f"{etichetta:<62} {co:>6} {cc:>6} {rp:>6.1f}% {nm:>7} "
              f"{'ok' if marc else 'NO':>5} {'ok' if rim else 'NO':>8} "
              f"{'ok' if lung else 'NO':>5}")
    print()
    print(f"ESITO: {'OK' if tutti_ok else 'NON OK'}")
    return 0 if tutti_ok else 1


if __name__ == "__main__":
    sys.exit(main())
