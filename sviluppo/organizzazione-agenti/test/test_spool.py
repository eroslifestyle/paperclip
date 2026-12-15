#!/usr/bin/env python3
"""Test di pk-spool e dell'hook paperclip_spool_output.py.

Eseguire da una cwd diversa da /tmp: python3 -I /percorso/test_spool.py
Usa una cartella spool temporanea (PK_SPOOL_DIR) per non toccare quella reale.
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

PK_SPOOL = "/home/mrxxx/.local/bin/pk-spool"
HOOK = "/home/mrxxx/.claude/hooks/paperclip_spool_output.py"
FAILURES = []


def check(name, condition, detail=""):
    status = "OK  " if condition else "FAIL"
    print(f"{status} {name}" + (f" -- {detail}" if detail and not condition else ""))
    if not condition:
        FAILURES.append(name)


def run_spool(command_args, spool_dir, extra_env=None):
    env = dict(os.environ)
    env["PK_SPOOL_DIR"] = spool_dir
    env["PAPERCLIP_RUN_ID"] = "runtest0123456789"
    env.pop("PK_SPOOL_OFF", None)
    if extra_env:
        env.update(extra_env)
    return subprocess.run(
        [sys.executable, "-I", PK_SPOOL, "--"] + command_args,
        capture_output=True,
        env=env,
        cwd=os.path.expanduser("~"),
    )


def run_bash(command, cwd):
    return subprocess.run(["bash", "-c", command], capture_output=True, cwd=cwd)


def run_hook(payload, env_overrides):
    env = {k: v for k, v in os.environ.items() if k not in ("PAPERCLIP_RUN_ID", "PK_SPOOL_OFF")}
    env.update(env_overrides)
    return subprocess.run(
        [sys.executable, "-I", HOOK],
        input=json.dumps(payload).encode(),
        capture_output=True,
        env=env,
    )


def test_large_output(spool_dir):
    result = run_spool(
        ["python3", "-c", "print('x'*61440)"], spool_dir
    )
    out = result.stdout
    spool_files = [f for f in os.listdir(spool_dir) if f.endswith(".txt")]
    check("grande: un file creato", len(spool_files) == 1, str(spool_files))
    check("grande: stdout < 5 KB", len(out) < 5 * 1024, str(len(out)))
    if spool_files:
        path = os.path.join(spool_dir, spool_files[0])
        data = open(path, "rb").read()
        expected = b"x" * 61440 + b"\n"
        check("grande: contenuto completo", data == expected, str(len(data)))
        digest = hashlib.sha256(data).hexdigest()
        check("grande: sha256 nel messaggio", digest.encode() in out)
        mode = oct(os.stat(path).st_mode & 0o777)
        check("grande: permessi 0600", mode == "0o600", mode)
        check("grande: nome AAAAMMGG-HHMMSS-run8-n.txt",
              spool_files[0].split("-")[2] == "runtest0" and spool_files[0].endswith("-1.txt"),
              spool_files[0])
        check("grande: exit code 0", result.returncode == 0)


def test_small_output(spool_dir):
    before = set(os.listdir(spool_dir))
    result = run_spool(["bash", "-c", "echo piccolo; echo due"], spool_dir)
    check("piccolo: output identico", result.stdout == b"piccolo\ndue\n", repr(result.stdout))
    check("piccolo: nessun file", set(os.listdir(spool_dir)) == before)


def test_exit_code_and_stderr(spool_dir):
    result = run_spool(["bash", "-c", "exit 3"], spool_dir)
    check("exit 3 propagato", result.returncode == 3, str(result.returncode))
    result = run_spool(["bash", "-c", "echo errore >&2"], spool_dir)
    check("stderr incluso", b"errore" in result.stdout)


def test_quoting_pipes_and_vars(spool_dir):
    cases = [
        "echo \"it's ok\" && echo 'doppi \"apici\"'",
        "VAR=abc; echo $VAR ${VAR}def",
        "printf 'a\\nb\\nc\\n' | wc -l",
        "false || echo recuperato",
        "echo 'ciao' ; ls -d /nonexistent_path_xyz 2>&1; echo fine",
    ]
    for command in cases:
        direct = run_bash(command, os.path.expanduser("~"))
        wrapped = run_spool(["bash", "-c", command], spool_dir)
        check(f"quoting uguale: {command[:40]}", direct.stdout == wrapped.stdout
              and direct.returncode == wrapped.returncode,
              repr(wrapped.stdout[:120]))


def test_old_files_purged(spool_dir):
    old_file = os.path.join(spool_dir, "20000101-000000-oldrun00-1.txt")
    with open(old_file, "w") as handle:
        handle.write("vecchio")
    eight_days_ago = time.time() - 8 * 24 * 3600
    os.utime(old_file, (eight_days_ago, eight_days_ago))
    run_spool(["bash", "-c", "echo ok"], spool_dir)
    check("file > 7 giorni cancellato", not os.path.exists(old_file))


def test_hook(spool_dir):
    base = {"tool_name": "Bash", "tool_input": {"command": "ls -la", "description": "lista", "timeout": 5000}}

    no_run = run_hook(base, {})
    check("hook senza PAPERCLIP_RUN_ID: nessun output", no_run.stdout == b"" and no_run.returncode == 0)

    with_run = run_hook(base, {"PAPERCLIP_RUN_ID": "abcdef1234"})
    response = json.loads(with_run.stdout)
    spec = response["hookSpecificOutput"]
    check("hook con RUN_ID: allow", spec["permissionDecision"] == "allow")
    updated = spec["updatedInput"]
    check("hook: description e timeout mantenuti",
          updated["description"] == "lista" and updated["timeout"] == 5000)
    check("hook: comando avvolto", updated["command"].startswith(PK_SPOOL + " -- bash -c "))

    heredoc = dict(base, tool_input={"command": "cat <<EOF\nciao\nEOF", "description": "d"})
    check("hook heredoc: nessun output", run_hook(heredoc, {"PAPERCLIP_RUN_ID": "abcdef1234"}).stdout == b"")

    background = dict(base, tool_input={"command": "sleep 5", "run_in_background": True})
    check("hook run_in_background: nessun output",
          run_hook(background, {"PAPERCLIP_RUN_ID": "abcdef1234"}).stdout == b"")

    amp = dict(base, tool_input={"command": "sleep 5 &"})
    check("hook comando che finisce con &: nessun output",
          run_hook(amp, {"PAPERCLIP_RUN_ID": "abcdef1234"}).stdout == b"")

    cd_cmd = dict(base, tool_input={"command": "cd /tmp"})
    check("hook cd: nessun output", run_hook(cd_cmd, {"PAPERCLIP_RUN_ID": "abcdef1234"}).stdout == b"")

    off = run_hook(base, {"PAPERCLIP_RUN_ID": "abcdef1234", "PK_SPOOL_OFF": "1"})
    check("hook PK_SPOOL_OFF=1: nessun output", off.stdout == b"")

    garbage = subprocess.run([sys.executable, "-I", HOOK], input=b"non json",
                             capture_output=True, env=dict(os.environ, PAPERCLIP_RUN_ID="x"))
    check("hook JSON invalido: exit 0 silenzioso", garbage.returncode == 0 and garbage.stdout == b"")

    samples = ["echo 'a b' \"c\"", "printf '%s\\n' $((2+3))", "echo x | tr x y",
               "false; echo rc=$?", "ls /nonexistent_zz 2>&1; echo fine"]
    for command in samples:
        direct = run_bash(command, os.path.expanduser("~"))
        hooked = run_hook({"tool_name": "Bash", "tool_input": {"command": command}},
                          {"PAPERCLIP_RUN_ID": "abcdef1234"})
        rewritten = json.loads(hooked.stdout)["hookSpecificOutput"]["updatedInput"]["command"]
        wrapped = subprocess.run(["bash", "-c", rewritten], capture_output=True,
                                 cwd=os.path.expanduser("~"),
                                 env=dict(os.environ, PK_SPOOL_DIR=spool_dir,
                                          PAPERCLIP_RUN_ID="abcdef1234"))
        check(f"hook riscritto == originale: {command[:35]}",
              direct.stdout == wrapped.stdout and direct.returncode == wrapped.returncode,
              repr(wrapped.stdout[:100]))


def main():
    spool_dir = tempfile.mkdtemp(prefix="pk-spool-test-")
    try:
        test_large_output(spool_dir)
        test_small_output(spool_dir)
        test_exit_code_and_stderr(spool_dir)
        test_quoting_pipes_and_vars(spool_dir)
        test_old_files_purged(spool_dir)
        test_hook(spool_dir)
    finally:
        shutil.rmtree(spool_dir, ignore_errors=True)
    print(f"\nRisultato: {'TUTTI OK' if not FAILURES else str(len(FAILURES)) + ' FALLITI'}")
    return 0 if not FAILURES else 1


if __name__ == "__main__":
    sys.exit(main())
