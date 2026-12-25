#!/usr/bin/env bash
set -euo pipefail
IFS=$'\n\t'

# The export is written under a temporary name and renamed once complete, so a killed
# job never leaves a truncated archive that looks valid.

BACKUP_DIR="${BACKUP_DIR:-/backup}"
RETENTION_DAYS="${RETENTION_DAYS:?required}"

name="paperless-$(date +%Y-%m-%d-%H%M)"
work="${BACKUP_DIR}/work"
trap 'rm -rf "${work}"' EXIT
rm -rf "${work}" && mkdir -p "${work}"

cd /usr/src/paperless/src
python3 manage.py document_exporter "${work}" --zip --zip-name "${name}" --no-progress-bar
python3 -m zipfile -t "${work}/${name}.zip"
mv "${work}/${name}.zip" "${BACKUP_DIR}/${name}.zip"

find "${BACKUP_DIR}" -maxdepth 1 -name 'paperless-*.zip' -mtime "+${RETENTION_DAYS}" -delete

echo "backup done:"
ls -lh "${BACKUP_DIR}"
