#!/bin/sh
# Cria as pastas antes de o CWA arrancar e passa-lhe a vez como processo 1.
set -e
mkdir -p /media/books/library /media/books/ingest
exec /init
