#!/usr/bin/env bash
# Backup monitoring: is there a recent, intact backup of this database?
# Run it from cron or a systemd timer after the nightly backup
# (infra/backup/). It prints one line and exits non-zero when something is
# wrong, so cron mail, a systemd OnFailure= unit or any monitor that watches
# exit codes raises the alarm.
#
#   scripts/backup_check.sh            # uses the env vars below
#
#   PGDATABASE             database whose dumps to check (hms_dev)
#   BACKUP_DIR             where backup.sh writes (./backups)
#   BACKUP_MAX_AGE_HOURS   newest dump must be younger than this (26)
#   BACKUP_MIN_BYTES       and at least this large (1024)
#
# Exit: 0 ok · 1 too old, too small or checksum mismatch · 2 no dump / bad config
set -euo pipefail
set +x

PGDATABASE="${PGDATABASE:-hms_dev}"
BACKUP_DIR="${BACKUP_DIR:-./backups}"
MAX_AGE_H="${BACKUP_MAX_AGE_HOURS:-26}"
MIN_BYTES="${BACKUP_MIN_BYTES:-1024}"

fail() { echo "backup-check: FAIL $1" >&2; exit "${2:-1}"; }
[[ "$PGDATABASE" =~ ^[A-Za-z0-9_]+$ ]] || fail "invalid database name" 2
[[ "$MAX_AGE_H" =~ ^[0-9]+$ && "$MIN_BYTES" =~ ^[0-9]+$ ]] || fail "limits must be integers" 2
[[ -d "$BACKUP_DIR" ]] || fail "backup directory $BACKUP_DIR does not exist" 2

# Newest dump of this database (timestamped names sort chronologically).
newest="$(find "$BACKUP_DIR" -maxdepth 1 -type f \
  \( -name "${PGDATABASE}_*.dump" -o -name "${PGDATABASE}_*.dump.age" -o -name "${PGDATABASE}_*.dump.gpg" \) \
  -printf '%f\n' | sort | tail -n 1)"
[[ -n "$newest" ]] || fail "no backup of $PGDATABASE in $BACKUP_DIR" 2
path="$BACKUP_DIR/$newest"

now="$(date +%s)"
mtime="$(stat -c %Y "$path")"
age_h=$(( (now - mtime) / 3600 ))
size="$(stat -c %s "$path")"

(( age_h < MAX_AGE_H )) || fail "newest backup $newest is ${age_h}h old (limit ${MAX_AGE_H}h)"
(( size >= MIN_BYTES )) || fail "newest backup $newest is only $size bytes (minimum $MIN_BYTES)"
[[ -f "$path.sha256" ]] || fail "checksum file missing for $newest"
( cd "$BACKUP_DIR" && sha256sum --check --status --strict "$newest.sha256" ) \
  || fail "checksum mismatch for $newest"

echo "backup-check: OK $newest (${age_h}h old, $size bytes, checksum verified)"
