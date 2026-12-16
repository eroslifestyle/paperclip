#!/bin/bash
PW=$(grep -o 'PGPASSWORD": "[^"]*' ~/.claude/scripts/sentinella-token.py | cut -d'"' -f3)
PGPASSWORD="$PW" /opt/metasploit-framework/embedded/bin/psql -h 127.0.0.1 -p 54329 -U paperclip -d paperclip "$@"
