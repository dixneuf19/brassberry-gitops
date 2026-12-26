#!/usr/bin/env bash
set -euo pipefail
IFS=$'\n\t'

# Same approach as karakeep: sqlite3 .backup for the database (safe with the app
# running), plain tar for the documents. The archive is renamed once complete, so a
# killed job never leaves a truncated file that looks valid.

DATA_DIR="${DATA_DIR:-/data}"
MEDIA_DIR="${MEDIA_DIR:-/media}"
BACKUP_DIR="${BACKUP_DIR:-/backup}"
RETENTION_DAYS="${RETENTION_DAYS:?required}"

name="paperless-$(date +%Y-%m-%d-%H%M).tar.gz"
work="${BACKUP_DIR}/work"
trap 'rm -rf "${work}"' EXIT
rm -rf "${work}" && mkdir -p "${work}/data"

sqlite3 "${DATA_DIR}/db.sqlite3" ".backup '${work}/data/db.sqlite3'"
sqlite3 "${work}/data/db.sqlite3" "PRAGMA integrity_check;" | grep -qx ok
chown -R 1000:1000 "${work}/data"

# Archive layout: data/db.sqlite3, media/documents/<files>
tar czf "${work}/${name}" \
  -C "${work}" data \
  -C "$(dirname "${MEDIA_DIR}")" "$(basename "${MEDIA_DIR}")"
mv "${work}/${name}" "${BACKUP_DIR}/${name}"

find "${BACKUP_DIR}" -maxdepth 1 -name 'paperless-*.tar.gz' \
  -mtime "+${RETENTION_DAYS}" -delete

echo "backup done:"
ls -lh "${BACKUP_DIR}"
