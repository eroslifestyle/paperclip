#!/usr/bin/env python3
"""Cambia l'account Anthropic (Claude) usato da tutta la flotta Paperclip.

Runbook: sviluppo/pk-ops/SWITCH-ACCOUNT-CLAUDE.md. Senza --esegui e' una prova a secco.
  stato                          account attuale, scadenze, coerenza file, cassaforte
  passa <account> [--esegui]     sposta la flotta su <account> (email, parte prima di @, o "personale")
  login <email>   [--esegui]     account senza token in cassaforte: salva l'uscente e prepara il login
  allinea         [--esegui]     dopo un login (o per riparare): propaga profilo, ripara link, clear-error
Non stampa mai token.
"""
import argparse
import glob
import json
import os
import subprocess
import sys
import time
import urllib.request
from datetime import datetime, timezone

HOME = os.path.expanduser("~")
PC = f"{HOME}/.paperclip"
SHARED = f"{PC}/claude-agenti-config"
CREDS = f"{SHARED}/.credentials.json"
PERSONAL_CREDS = f"{HOME}/.claude/.credentials.json"
PERSONAL_JSON = f"{HOME}/.claude.json"
VAULT = f"{PC}/account-claude"
API = "http://127.0.0.1:3100/api"
SANDBOX_ISOLAMENTO = "/mnt/nvme2/projects/Progetti/PragmaKreative/marketing/libreria/sicurezza/scudo-segretarie/isolamento.py"
RUNNING_POLL_S = 15
DEFAULT_WAIT_MIN = 15


def profile_jsons():
    return [f"{SHARED}/.claude.json", f"{PC}/claude-android-config/.claude.json"] + sorted(
        glob.glob(f"{PC}/instances/default/companies/*/agents/*/config-claude/.claude.json"))


def cred_links():
    return [f"{PC}/claude-android-config/.credentials.json"] + sorted(
        glob.glob(f"{PC}/instances/default/companies/*/agents/*/config-claude/.credentials.json"))


def load(path):
    with open(path) as fh:
        return json.load(fh)


def write_json(path, data, mode=0o600):
    tmp = f"{path}.tmp-switch"
    with open(tmp, "w") as fh:
        json.dump(data, fh, indent=2)
    os.chmod(tmp, mode)
    os.replace(tmp, path)


def email_of(path):
    try:
        return (load(path).get("oauthAccount") or {}).get("emailAddress")
    except (OSError, ValueError):
        return None


def fmt_ts(value):
    if not value:
        return "?"
    secs = value / 1000 if value > 1e12 else value
    return datetime.fromtimestamp(secs, timezone.utc).astimezone().strftime("%Y-%m-%d %H:%M")


def refresh_valid(cred_path):
    oauth = load(cred_path).get("claudeAiOauth") or {}
    exp = oauth.get("refreshTokenExpiresAt") or 0
    return (exp / 1000 if exp > 1e12 else exp) > time.time(), fmt_ts(exp)


def personal_email():
    return email_of(PERSONAL_JSON)


def is_personal_link():
    return os.path.islink(CREDS) and os.path.realpath(CREDS) == os.path.realpath(PERSONAL_CREDS)


def resolve(name):
    if name in ("personale", "giorgio"):
        return personal_email()
    if "@" in name:
        return name
    known = {os.path.basename(p) for p in glob.glob(f"{VAULT}/*@*")} | {personal_email(),
                                                                        email_of(f"{SHARED}/.claude.json")}
    hits = [e for e in known if e and e.split("@")[0] == name]
    if len(hits) != 1:
        sys.exit(f"Account '{name}' non risolto (trovati: {hits}). Usa l'email completa.")
    return hits[0]


def api(method, path):
    req = urllib.request.Request(f"{API}{path}", method=method, data=b"{}" if method == "POST" else None,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read() or b"null")


def all_agents():
    return [a for c in api("GET", "/companies") for a in api("GET", f"/companies/{c['id']}/agents")]


def wait_no_running(max_min):
    deadline = time.time() + max_min * 60
    while True:
        running = [a["name"] for a in all_agents() if a.get("status") == "running"]
        if not running:
            return
        if time.time() > deadline:
            sys.exit(f"STOP: agenti ancora in corsa dopo {max_min} min: {running}. Riprova o --attendi N.")
        print(f"  attendo, in corsa: {running}")
        time.sleep(RUNNING_POLL_S)


def profile_from(path):
    data = load(path)
    return {"email": (data.get("oauthAccount") or {}).get("emailAddress"),
            "oauthAccount": data.get("oauthAccount"), "userID": data.get("userID")}


def save_outgoing(do):
    prof = profile_from(f"{SHARED}/.claude.json")
    dest = f"{VAULT}/{prof['email']}"
    if is_personal_link():
        print(f"  uscente {prof['email']} = account personale (link): nessun token da salvare")
        return
    print(f"  uscente {prof['email']}: token SPOSTATI in {dest}/ (non copiati)")
    if do:
        os.makedirs(dest, mode=0o700, exist_ok=True)
        write_json(f"{dest}/profilo.json", prof)
        os.replace(CREDS, f"{dest}/.credentials.json")


def install_target(email, do):
    if email == personal_email():
        print(f"  entrante {email} = personale: link {CREDS} -> {PERSONAL_CREDS}")
        if do:
            if os.path.lexists(CREDS):
                os.remove(CREDS)
            os.symlink(PERSONAL_CREDS, CREDS)
        return profile_from(PERSONAL_JSON)
    src = f"{VAULT}/{email}/.credentials.json"
    print(f"  entrante {email}: token spostati da {src}")
    if do:
        os.replace(src, CREDS)
        os.chmod(CREDS, 0o600)
    return load(f"{VAULT}/{email}/profilo.json")


def check_target(email):
    if email == personal_email():
        return
    src = f"{VAULT}/{email}/.credentials.json"
    if not os.path.exists(src):
        sys.exit(f"STOP: nessun token in cassaforte per {email}. Serve un login: login {email}")
    ok, exp = refresh_valid(src)
    if not ok:
        sys.exit(f"STOP: token di {email} scaduti ({exp}). Serve un login: login {email}")


def apply_profile(prof, do):
    for path in profile_jsons():
        if not os.path.exists(path) or email_of(path) == prof["email"]:
            continue
        print(f"  profilo {email_of(path)} -> {prof['email']}: {path}")
        if do:
            data = load(path)
            data["oauthAccount"], data["userID"] = prof["oauthAccount"], prof["userID"]
            write_json(path, data, os.stat(path).st_mode & 0o777)


def repair_links(do):
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    for path in cred_links():
        if os.path.islink(path) and os.path.realpath(path) == os.path.realpath(CREDS):
            continue
        print(f"  link da riparare: {path}")
        if do:
            if os.path.lexists(path) and not os.path.islink(path):
                orfani = f"{VAULT}/_orfani"
                os.makedirs(orfani, mode=0o700, exist_ok=True)
                os.replace(path, f"{orfani}/{stamp}-{path.split('/agents/')[-1].split('/')[0]}.json")
            elif os.path.lexists(path):
                os.remove(path)
            os.symlink(CREDS, path)


def clear_errors(do):
    for agent in all_agents():
        if agent.get("status") != "error" or agent.get("lifecycleState") != "ready":
            continue
        print(f"  clear-error: {agent['name']}")
        if do:
            api("POST", f"/agents/{agent['id']}/clear-error")


def auth_status():
    env = dict(os.environ, CLAUDE_CONFIG_DIR=SHARED)
    out = subprocess.run(["claude", "auth", "status"], env=env, capture_output=True, text=True, timeout=60)
    try:
        data = json.loads(out.stdout)
        return f"{data.get('email')} loggedIn={data.get('loggedIn')} scade={data.get('loginExpiresAt')}"
    except ValueError:
        return f"ERRORE: {out.stderr.strip()[:200]}"


def cmd_stato(_args):
    mode = "LINK al personale" if is_personal_link() else ("file" if os.path.exists(CREDS) else "ASSENTE")
    print(f"File condiviso: {CREDS} ({mode})")
    if os.path.exists(CREDS):
        oauth = load(CREDS).get("claudeAiOauth") or {}
        print(f"  access scade {fmt_ts(oauth.get('expiresAt'))}, refresh scade {fmt_ts(oauth.get('refreshTokenExpiresAt'))}")
    print(f"claude auth status: {auth_status()}")
    print(f"Account personale (~/.claude, non si tocca): {personal_email()}")
    emails = {}
    for path in profile_jsons():
        emails.setdefault(email_of(path), []).append(path)
    print("Profili .claude.json:", {k: len(v) for k, v in emails.items()})
    bad = [p for p in cred_links() if os.path.realpath(p) != os.path.realpath(CREDS)]
    print(f"Link credenziali: {len(cred_links()) - len(bad)}/{len(cred_links())} ok", bad or "")
    iso = open(SANDBOX_ISOLAMENTO, encoding="utf-8").read() if os.path.exists(SANDBOX_ISOLAMENTO) else ""
    sandbox_ok = '".claude/.credentials.json"' in iso and 'CONFIG_CONDIVISA}/.credentials.json"' in iso
    print(f"Sandbox segretarie (CONFIG_RO monta le credenziali): {'ok' if sandbox_ok else 'KO, vedi runbook'}")
    print("Cassaforte:")
    for path in sorted(glob.glob(f"{VAULT}/*@*/.credentials.json")):
        ok, exp = refresh_valid(path)
        print(f"  {path.split('/')[-2]}: refresh {'valido' if ok else 'SCADUTO'} fino a {exp}")
    agents = all_agents()
    print("Agenti:", {s: sum(1 for a in agents if a.get("status") == s) for s in {a.get("status") for a in agents}})


def cmd_passa(args):
    target = resolve(args.account)
    current = email_of(f"{SHARED}/.claude.json")
    print(f"{'ESEGUO' if args.esegui else 'PROVA A SECCO'}: {current} -> {target}")
    if target == current:
        print("  gia' su questo account: eseguo solo allinea")
        return cmd_allinea(args)
    check_target(target)
    if args.esegui:
        wait_no_running(args.attendi)
    save_outgoing(args.esegui)
    prof = install_target(target, args.esegui)
    apply_profile(prof, args.esegui)
    repair_links(args.esegui)
    clear_errors(args.esegui)
    if args.esegui:
        print(f"Verifica: {auth_status()}")


def cmd_login(args):
    target = args.account
    print(f"{'ESEGUO' if args.esegui else 'PROVA A SECCO'}: preparo login di {target}")
    if args.esegui:
        wait_no_running(args.attendi)
    save_outgoing(args.esegui)
    if args.esegui and os.path.lexists(CREDS):
        os.remove(CREDS)
    print("Ora Eros esegue (browser):\n"
          f"  CLAUDE_CONFIG_DIR={SHARED} claude auth login --email {target}\n"
          f"poi: {sys.argv[0]} allinea --esegui")


def cmd_allinea(args):
    prof = profile_from(f"{SHARED}/.claude.json")
    print(f"{'ESEGUO' if args.esegui else 'PROVA A SECCO'}: allineo tutto su {prof['email']}")
    apply_profile(prof, args.esegui)
    repair_links(args.esegui)
    clear_errors(args.esegui)
    print(f"Verifica: {auth_status()}")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("stato").set_defaults(fn=cmd_stato)
    for name, fn, has_account in (("passa", cmd_passa, True), ("login", cmd_login, True), ("allinea", cmd_allinea, False)):
        sp = sub.add_parser(name)
        if has_account:
            sp.add_argument("account")
        sp.add_argument("--esegui", action="store_true")
        sp.add_argument("--attendi", type=int, default=DEFAULT_WAIT_MIN, help="minuti max di attesa agenti in corsa")
        sp.set_defaults(fn=fn)
    args = parser.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
