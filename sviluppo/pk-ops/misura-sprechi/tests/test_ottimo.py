"""Test della fase ottimo: regola della prova, finestre, righe metriche, repo git."""
import functools
import json
import os
import re
import sqlite3
import stat
import subprocess
import sys
from datetime import date, datetime, timezone

import pytest

DIR_MISURA = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, DIR_MISURA)

import ottimo  # noqa: E402

GIORNO = date(2026, 12, 18)


@pytest.fixture(autouse=True)
def gruppi_assenti(tmp_path, monkeypatch):
    """Nessun test legge il gruppi.json reale: senza file la fase non emette righe gruppo."""
    monkeypatch.setattr(ottimo, "GRUPPI_ESPERIMENTO", str(tmp_path / "nessun-gruppi.json"))


@pytest.mark.parametrize("testo", [
    "Fatto, commit 3fa9c21 pushato in locale",
    "Modificato /mnt/nvme2/projects/Progetti/x/y.py riga 12",
    "Vedi https://example.com/esito",
    "pytest: 14 passed in 0.8s",
    "Suite verde OK 12/12",
    "verifica: exit 0",
    "Test: PASS",
])
def test_ha_prova_positivi(testo):
    assert ottimo.ha_prova(testo) is True


@pytest.mark.parametrize("testo", [
    "",
    None,
    "Fatto, funziona, grazie",
    "Ho sistemato tutto, ora va",
    "numero di run 1797666996 e id 1234567890",
    "UUID 3f2a1b9c-4d5e-6f70-8a9b-0c1d2e3f4a5b senza altro",
    "and/or da scegliere",
    "il test è PASSAGGIO intermedio",
    "vedi http://127.0.0.1:3100/api/issues",
    "ha passed la review",
    "chiamo /api/issues e poi /v1/metriche",
])
def test_ha_prova_negativi(testo):
    assert ottimo.ha_prova(testo) is False


def test_righe_prova_body_vuoto_diventa_none():
    riga = {"identifier": "KRE-1", "titolo": "t", "body": "", "ha_agente": "f", "log_refs": ""}
    assert ottimo.righe_prova([riga])[0]["body"] is None


@pytest.mark.parametrize("valore, atteso", [("t", True), ("f", False), (True, True), ("", False)])
def test_righe_prova_ha_agente_come_booleano(valore, atteso):
    riga = {"identifier": "KRE-1", "body": "x", "ha_agente": valore, "log_refs": ""}
    assert ottimo.righe_prova([riga])[0]["ha_agente"] is atteso


def test_righe_prova_percorsi_sotto_radice(tmp_path):
    radice = tmp_path / "run-logs"
    radice.mkdir()
    riga = {"identifier": "KRE-1", "body": "x", "ha_agente": "t", "log_refs": "a/b.ndjson|"}
    prova = ottimo.righe_prova([riga], radice=str(radice))[0]
    assert prova["log_paths"] == [os.path.realpath(radice / "a" / "b.ndjson")]


def test_righe_prova_scarta_path_traversal(tmp_path):
    radice = tmp_path / "run-logs"
    radice.mkdir()
    riga = {"identifier": "KRE-1", "body": "x", "ha_agente": "t",
            "log_refs": "../../etc/passwd"}
    assert ottimo.righe_prova([riga], radice=str(radice))[0]["log_paths"] == []


def test_righe_prova_log_refs_vuoto_nessun_percorso(tmp_path):
    riga = {"identifier": "KRE-1", "body": "x", "ha_agente": "t", "log_refs": ""}
    assert ottimo.righe_prova([riga], radice=str(tmp_path))[0]["log_paths"] == []


def test_finestra_giorno_ora_solare_roma():
    da, a = ottimo.finestra_giorno(GIORNO)
    assert da == datetime(2026, 12, 17, 23, 0, tzinfo=timezone.utc).timestamp()
    assert a - da == 24 * 3600


@pytest.mark.parametrize("giorno, ore", [
    (date(2026, 7, 1), 24),
    (date(2026, 3, 29), 23),   # passaggio all'ora legale
    (date(2026, 10, 25), 25),  # ritorno all'ora solare
])
def test_finestra_giorno_segue_il_cambio_ora(giorno, ore):
    da, a = ottimo.finestra_giorno(giorno)
    assert a - da == ore * 3600


def test_ts_metrica_mezzogiorno_roma():
    ts = ottimo.ts_metrica(GIORNO).isoformat(timespec="seconds")
    assert ts == "2026-12-18T12:00:00+01:00"


def test_giorni_completi_dal_piu_recente():
    assert ottimo.giorni_completi(3, date(2026, 12, 19)) == [
        date(2026, 12, 18), date(2026, 12, 17), date(2026, 12, 16)]


def test_righe_metriche_formato_medico():
    misure = {"token": 1500, "errori": 2}
    righe = ottimo.righe_metriche(GIORNO, "paperclip", misure, "host-x", "2026-12-19T09:12:03Z")
    assert len(righe) == 2
    token = next(r for r in righe if r["nome"] == "ottimo.token")
    assert token["ts"] == "2026-12-18T12:00:00+01:00"
    assert token["valore"] == 1500.0
    assert token["unita"] == "token"
    assert token["etichette"] == {"perimetro": "paperclip", "componente": "tutto",
                                  "giorno": "2026-12-18", "inviato": "2026-12-19T09:12:03Z"}
    assert token["servizio"] == "misura-sprechi" and token["host"] == "host-x"
    assert token[ottimo.CHIAVE_ROTTA] == "metriche"


def test_chiave_rotta_uguale_alla_libreria_medico():
    if ottimo.PERCORSO_LIBRERIA not in sys.path:
        sys.path.insert(0, ottimo.PERCORSO_LIBRERIA)
    from pk_medico_log.trasporto import CHIAVE_ROTTA
    assert ottimo.CHIAVE_ROTTA == CHIAVE_ROTTA


def _consulta_paperclip(token="1000", errori="2", righe_done=()):
    def consulta(sql):
        if "cost_events" in sql:
            return [{"valore": token}]
        if "status in ('failed'" in sql:
            return [{"valore": errori}]
        if "from issues i left join" in sql:
            return list(righe_done)
        raise AssertionError(f"SQL inatteso: {sql[:60]}")
    return consulta


def test_misure_paperclip_senza_haiku_classi_locali():
    righe = [
        {"identifier": "KRE-1", "titolo": "a", "body": "verifica: exit 0", "ha_agente": "t",
         "log_refs": ""},
        {"identifier": "KRE-2", "titolo": "b", "body": "", "ha_agente": "f", "log_refs": ""},
        {"identifier": "KRE-3", "titolo": "c", "body": "", "ha_agente": "t", "log_refs": ""},
    ]
    metriche = ottimo.misure_paperclip(_consulta_paperclip("1000", "2", righe), GIORNO)
    assert metriche["risultati_verificati"] == 1.0
    assert metriche["registrazioni"] == 1.0
    assert metriche["muti"] == 1.0
    assert metriche["token"] == 1000
    assert metriche["errori"] == 2
    assert "allucinazioni" not in metriche


def test_misure_paperclip_completo_salva_casi_con_permessi_0600(tmp_path, monkeypatch):
    import prova_fine_run as pfr
    chiamate = []

    def haiku_finto(prompt):
        chiamate.append(prompt)
        return '[{"id": "KRE-7", "verdetto": "ok", "motivo": "m"}]', 50

    monkeypatch.setattr(pfr, "chiama_haiku_cli", haiku_finto)
    monkeypatch.setattr(ottimo, "scrivi_casi",
                        functools.partial(ottimo.scrivi_casi, cartella=str(tmp_path)))
    righe = [{"identifier": "KRE-7", "titolo": "t", "body": "Correzione: nessun esito",
              "ha_agente": "t", "log_refs": ""}]
    metriche = ottimo.misure_paperclip(_consulta_paperclip("10000000", "0", righe), GIORNO,
                                       completo=True)
    assert len(chiamate) == 1
    assert metriche["allucinazioni"] == 0.0
    assert metriche["costo_sistema_token"] == 50.0
    file_casi = tmp_path / "ottimo-casi-2026-12-18.json"
    assert stat.S_IMODE(os.stat(file_casi).st_mode) == 0o600
    assert json.loads(file_casi.read_text(encoding="utf-8"))["giorno"] == "2026-12-18"


def test_scrivi_casi_scrittura_atomica_senza_temporanei(tmp_path):
    percorso = ottimo.scrivi_casi(GIORNO, {"decisioni": 1.0}, [], cartella=str(tmp_path))
    assert os.path.basename(percorso) == "ottimo-casi-2026-12-18.json"
    assert sorted(os.listdir(tmp_path)) == ["ottimo-casi-2026-12-18.json"]


def test_scrivi_casi_replace_fallito_rilancia_e_cancella_temporaneo(tmp_path, monkeypatch):
    def replace_rotto(origine, destinazione):
        raise OSError("replace finto")

    monkeypatch.setattr(ottimo.os, "replace", replace_rotto)
    with pytest.raises(OSError, match="replace finto"):
        ottimo.scrivi_casi(GIORNO, {"decisioni": 1.0}, [], cartella=str(tmp_path))
    assert os.listdir(tmp_path) == []


def test_misure_paperclip_guasto_prova_conserva_token_ed_errori(monkeypatch, capsys):
    import prova_fine_run as pfr

    def valuta_rotta(*args, **kwargs):
        raise RuntimeError("guasto finto")

    monkeypatch.setattr(pfr, "valuta_giorno", valuta_rotta)
    righe = [{"identifier": "KRE-9", "titolo": "t", "body": "Correzione", "ha_agente": "t",
              "log_refs": ""}]
    metriche = ottimo.misure_paperclip(_consulta_paperclip("1000", "2", righe), GIORNO)
    assert metriche == {"token": 1000, "errori": 2}
    assert "prova_fine_run 2026-12-18: guasto finto" in capsys.readouterr().err


def test_token_claude_code_esclude_altre_fonti(tmp_path):
    ledger = tmp_path / "ledger.db"
    da, a = ottimo.finestra_giorno(GIORNO)
    db = sqlite3.connect(ledger)
    db.execute("create table usage_events(event_uuid text primary key, ts integer, source text,"
               " input_tokens integer, output_tokens integer, cache_read_tokens integer,"
               " cache_creation_tokens integer)")
    db.executemany("insert into usage_events values (?,?,?,?,?,?,?)", [
        ("1", da + 10, "claude_code", 10, 20, 30, 40),
        ("2", a + 10, "claude_code", 1000, 0, 0, 0),
        ("3", da + 10, "litellm", 5000, 0, 0, 0),
        ("4", da + 20, "claude_code", None, 5, None, None),
    ])
    db.commit()
    db.close()
    assert ottimo.token_claude_code(str(ledger), GIORNO) == 10 + 20 + 30 + 40 + 5


def test_trova_repo_profondita_due(tmp_path):
    for percorso in ("A/.git", "B/C/.git", "D/E/F/.git", ".nascosto/.git"):
        (tmp_path / percorso).mkdir(parents=True)
    trovati = sorted(os.path.relpath(p, tmp_path) for p in ottimo.trova_repo(str(tmp_path)))
    assert trovati == ["A", os.path.join("B", "C")]


def test_commit_del_giorno_su_repo_vero(tmp_path):
    repo = tmp_path / "r"
    repo.mkdir()
    env = {**os.environ, "GIT_AUTHOR_DATE": "2026-12-18T10:00:00+01:00",
           "GIT_COMMITTER_DATE": "2026-12-18T10:00:00+01:00",
           "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t",
           "GIT_COMMITTER_EMAIL": "t@t"}
    subprocess.run(["git", "-C", str(repo), "init", "-q"], check=True)
    subprocess.run(["git", "-C", str(repo), "commit", "-q", "--allow-empty", "-m", "x"],
                   check=True, env=env)
    assert len(ottimo.commit_del_giorno(str(repo), GIORNO)) == 1
    assert ottimo.commit_del_giorno(str(repo), date(2026, 12, 17)) == set()


def test_esegui_fase_prova_non_invia(capsys, monkeypatch):
    def consulta(sql):
        return [{"valore": "0"}]
    monkeypatch.setattr(ottimo, "misure_giorno", lambda c, l, g, completo=False: {})
    adesso = datetime(2026, 12, 19, 13, 0, tzinfo=ottimo.FUSO)
    totale = ottimo.esegui_fase(consulta, "/inesistente.db", 1, True, adesso)
    assert totale == 1  # solo orfani di oggi: adesso è dopo le 12
    assert "ottimo.orfani" in capsys.readouterr().out


def test_esegui_fase_prova_non_chiama_haiku(capsys, monkeypatch, tmp_path):
    import prova_fine_run as pfr
    chiamate = []
    monkeypatch.setattr(pfr, "chiama_haiku_cli", lambda prompt: chiamate.append(prompt))
    monkeypatch.setattr(ottimo, "scrivi_casi",
                        functools.partial(ottimo.scrivi_casi, cartella=str(tmp_path)))
    monkeypatch.setattr(ottimo, "misure_claude_code", lambda percorso, giorno: {"token": 0})
    righe = [{"identifier": "KRE-9", "titolo": "t", "body": "Correzione: nessun esito",
              "ha_agente": "t", "log_refs": ""}]
    consulta = _consulta_paperclip("1000", "0", righe)
    adesso = datetime(2026, 12, 19, 9, 0, tzinfo=ottimo.FUSO)
    ottimo.esegui_fase(consulta, "/inesistente.db", 1, True, adesso)
    assert chiamate == []
    assert list(tmp_path.iterdir()) == []  # in prova nessun file dei casi
    assert "ottimo.senza_prova" in capsys.readouterr().out


def test_ora_invio_iso_utc_con_z():
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", ottimo.ora_invio())


def test_esegui_fase_stesso_inviato_su_tutte_le_righe(capsys, monkeypatch):
    misure = {"paperclip": {"token": 1, "errori": 0}, "claude-code": {"token": 2}}
    monkeypatch.setattr(ottimo, "misure_giorno", lambda c, l, g, completo=False: misure)
    adesso = datetime(2026, 12, 19, 9, 0, tzinfo=ottimo.FUSO)
    ottimo.esegui_fase(lambda sql: [{"valore": "0"}], "/inesistente.db", 2, True, adesso)
    righe = [json.loads(riga) for riga in capsys.readouterr().out.splitlines()]
    assert len(righe) == 6  # 2 giorni × (2 + 1) misure
    inviati = {riga["etichette"]["inviato"] for riga in righe}
    assert len(inviati) == 1
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", inviati.pop())


def test_trasporto_medico_non_lascia_il_token_nell_ambiente(monkeypatch, tmp_path):
    monkeypatch.delenv("PK_MEDICO_TOKEN", raising=False)
    monkeypatch.setenv("MEDICO_TOKEN_LEOBOX_PONTE", "segreto-di-prova")
    monkeypatch.setenv("PK_MEDICO_SPOOL", str(tmp_path))
    monkeypatch.setenv("PK_MEDICO_SOCK", str(tmp_path / "assente.sock"))
    trasp = ottimo.trasporto_medico()
    assert trasp.token == "segreto-di-prova"
    assert "MEDICO_TOKEN_LEOBOX_PONTE" not in os.environ
    assert "PK_MEDICO_TOKEN" not in os.environ


UUID_A = "11111111-2222-3333-4444-555555555555"
UUID_B = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"


def _scrivi_gruppi(percorso, prova=(UUID_A,), controllo=(UUID_B,)):
    dati = {"esperimento": "istruzioni-corte", "radice_agenti": "x",
            "prova": [{"id": id_, "nome": f"p{n}"} for n, id_ in enumerate(prova)],
            "controllo": [{"id": id_, "nome": f"c{n}"} for n, id_ in enumerate(controllo)]}
    percorso.write_text(json.dumps(dati), encoding="utf-8")
    return str(percorso)


def _consulta_finta(sql):
    # Il ticket generale (SQL_DONE) ha il lateral: restituisce nessun ticket.
    return [] if "lateral" in sql else [{"valore": 2}]


def test_leggi_gruppi_assente_none(tmp_path):
    assert ottimo.leggi_gruppi(str(tmp_path / "manca.json")) is None


def test_leggi_gruppi_id_non_uuid_valueerror(tmp_path):
    percorso = _scrivi_gruppi(tmp_path / "g.json", prova=("abc' or 1=1 --",))
    with pytest.raises(ValueError):
        ottimo.leggi_gruppi(percorso)


def test_leggi_gruppi_voce_senza_id_valueerror(tmp_path):
    percorso = tmp_path / "g.json"
    percorso.write_text(json.dumps({"prova": [{"nome": "x"}], "controllo": []}), encoding="utf-8")
    with pytest.raises(ValueError):
        ottimo.leggi_gruppi(str(percorso))


def test_leggi_gruppi_ok(tmp_path):
    percorso = _scrivi_gruppi(tmp_path / "g.json", prova=(UUID_A,), controllo=(UUID_B,))
    assert ottimo.leggi_gruppi(percorso) == {"gruppo-prova": [UUID_A],
                                             "gruppo-controllo": [UUID_B]}


def test_misure_gruppi_ids_nella_sql_e_valori():
    sql_viste = []

    def consulta(sql):
        sql_viste.append(sql)
        return _consulta_finta(sql)

    gruppi = {"gruppo-prova": [UUID_A], "gruppo-controllo": [UUID_B]}
    risultato = ottimo.misure_gruppi(consulta, GIORNO, gruppi)
    assert set(risultato) == {"gruppo-prova", "gruppo-controllo"}
    assert risultato["gruppo-prova"]["token"] == 2
    assert risultato["gruppo-prova"]["run"] == 2
    assert risultato["gruppo-prova"]["errori"] == 2
    assert risultato["gruppo-prova"]["blocchi"] == 2
    assert "risultati_verificati" in risultato["gruppo-controllo"]
    assert any(f"'{UUID_A}'" in sql and "cost_events" in sql for sql in sql_viste)
    assert any(f"'{UUID_B}'" in sql and "heartbeat_runs" in sql for sql in sql_viste)
    assert any(f"i.assignee_agent_id in ('{UUID_A}')" in sql for sql in sql_viste)


def test_sql_done_generale_senza_filtro_invariata():
    sql = " ".join(ottimo.SQL_DONE.format(da=1, a=2, filtro="").split())
    assert sql.endswith("and coalesce(i.completed_at, i.updated_at) < to_timestamp(2)")
    assert "assignee_agent_id in" not in sql


def test_esegui_fase_gruppi_righe_per_componente(tmp_path, monkeypatch, capsys):
    percorso = _scrivi_gruppi(tmp_path / "g.json")
    monkeypatch.setattr(ottimo, "GRUPPI_ESPERIMENTO", percorso)
    monkeypatch.setattr(ottimo, "misure_giorno", lambda c, l, g, completo=False: {})
    adesso = datetime(2026, 12, 19, 8, tzinfo=timezone.utc)
    ottimo.esegui_fase(_consulta_finta, "/x/ledger", 1, True, adesso)
    righe = [json.loads(riga) for riga in capsys.readouterr().out.splitlines() if riga.strip()]
    componenti = {riga["etichette"]["componente"] for riga in righe}
    assert componenti == {"gruppo-prova", "gruppo-controllo"}
    nomi_prova = {riga["nome"] for riga in righe
                  if riga["etichette"]["componente"] == "gruppo-prova"}
    assert nomi_prova >= {"ottimo.token", "ottimo.run", "ottimo.errori", "ottimo.blocchi"}
    for riga in righe:
        atteso = "token" if riga["nome"].endswith("token") else "conteggio"
        assert riga["unita"] == atteso


def test_esegui_fase_guasto_gruppi_non_ferma_perimetri(tmp_path, monkeypatch, capsys):
    percorso = _scrivi_gruppi(tmp_path / "g.json")
    monkeypatch.setattr(ottimo, "GRUPPI_ESPERIMENTO", percorso)
    monkeypatch.setattr(ottimo, "misure_giorno",
                        lambda c, l, g, completo=False: {"paperclip": {"token": 7}})

    def guasta(*args, **kwargs):
        raise RuntimeError("db giu")

    monkeypatch.setattr(ottimo, "misure_gruppi", guasta)
    adesso = datetime(2026, 12, 19, 8, tzinfo=timezone.utc)
    ottimo.esegui_fase(_consulta_finta, "/x/ledger", 1, True, adesso)
    righe = [json.loads(riga) for riga in capsys.readouterr().out.splitlines() if riga.strip()]
    assert any(riga["nome"] == "ottimo.token" and riga["valore"] == 7.0
               and riga["etichette"]["componente"] == "tutto" for riga in righe)


def test_esegui_fase_gruppi_file_invalido_avvisa_e_prosegue(tmp_path, monkeypatch, capsys):
    percorso = _scrivi_gruppi(tmp_path / "g.json", prova=("non-uuid",))
    monkeypatch.setattr(ottimo, "GRUPPI_ESPERIMENTO", percorso)
    monkeypatch.setattr(ottimo, "misure_giorno",
                        lambda c, l, g, completo=False: {"paperclip": {"token": 7}})
    adesso = datetime(2026, 12, 19, 8, tzinfo=timezone.utc)
    ottimo.esegui_fase(_consulta_finta, "/x/ledger", 1, True, adesso)
    out, err = capsys.readouterr()
    assert "non UUID" in err
    assert '"componente": "tutto"' in out
