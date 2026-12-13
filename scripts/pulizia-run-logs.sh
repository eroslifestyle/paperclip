#!/bin/bash
# Paperclip: run-logs oltre 14 giorni archiviati in zstd su /mnt/backup e poi tolti dal disco di lavoro.
# Stessa soglia di pulizia-eventi-run.mjs (heartbeat_run_events a 14 giorni). Riorganizzazione tempi e GB, 13/12/2026.
# Si cancella solo cio' che e' finito in un archivio verificato (zstd -t + elenco identico).
set -euo pipefail
GIORNI=14
RL="$HOME/.paperclip/instances/default/data/run-logs"
DEST=/mnt/backup/backup/paperclip/run-logs
STAMP=$(date +%Y%m%d-%H%M)
ELENCO=$(mktemp); trap 'rm -f "$ELENCO" "$ELENCO.arch"' EXIT
mkdir -p "$DEST"
cd "$RL"
find . -type f -mtime +"$GIORNI" -printf '%P\n' | sort > "$ELENCO"
N=$(wc -l < "$ELENCO")
[ "$N" -gt 0 ] || { echo "ok: nessun run-log oltre $GIORNI giorni"; exit 0; }
ARCH="$DEST/run-logs-$STAMP.tar.zst"
tar --create --files-from="$ELENCO" | zstd -q -T4 -10 -o "$ARCH"
zstd -q -t "$ARCH"
zstd -q -dc "$ARCH" | tar --list | sort > "$ELENCO.arch"
cmp -s "$ELENCO" "$ELENCO.arch" || { echo "STOP: l'archivio non contiene tutti i file, niente cancellato" >&2; exit 1; }
xargs -d '\n' rm -f -- < "$ELENCO"
find . -mindepth 1 -type d -empty -delete
echo "ok: $N run-log archiviati in $ARCH ($(du -h "$ARCH" | cut -f1)), restano $(du -sh . | cut -f1)"
