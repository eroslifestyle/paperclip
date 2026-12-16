#!/bin/bash
# Password del DB da secret paperclip-db (mai in chiaro).
exec /home/mrxxx/.local/bin/secret run paperclip-db -- /opt/metasploit-framework/embedded/bin/psql -h 127.0.0.1 -p 54329 -U paperclip -d paperclip "$@"
