#!/bin/bash
# Paperless backup for a Synology NAS (Container Manager / Docker), run as root.
#
#   bash paperless-backup.sh [--parts database,documents,data,config] [--lang de|en] [--run-id ID]
#
# Stops Paperless briefly, saves the selected parts, starts it again and then
# verifies the backup: the database is restored in a throwaway container and
# every document file is compared with its checksum from the database.
#
# Old backups are never deleted. Progress: STATUS.txt, result: result.txt,
# both next to this script.

set -Eeuo pipefail
export PATH="/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin:$PATH"
umask 077

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP="${APP:-paperless}"
DB="${DB:-paperless-db}"
TARGET="${TARGET:-$HERE/backups}"
RESERVE_KB="${RESERVE_KB:-20971520}"          # keep 20 GB free
TEST="paperless-backup-test-$$"
PARTS="database,documents,data,config"
UI=de
RUN_ID=manual

while [ $# -gt 0 ]; do
    case "$1" in
        --parts)  PARTS="${2:-}"; shift 2 ;;
        --lang)   UI="${2:-}"; shift 2 ;;
        --run-id) RUN_ID="${2:-}"; shift 2 ;;
        *) echo "Unknown option: $1" >&2; exit 2 ;;
    esac
done

STATUS="$HERE/STATUS.txt"
RESULT="$HERE/result.txt"
BACKUP="$TARGET/$(date +%Y-%m-%d_%H%M%S)"
APP_STOPPED=0
TEST_RUNNING=0
DONE=0

t()    { if [ "$UI" = en ]; then STEP="$2"; else STEP="$1"; fi; }   # t "deutsch" "english"
say()  { t "$1" "$2"; printf '%s  %s\n' "$(date '+%Y-%m-%d %H:%M:%S')" "$STEP" | tee -a "$STATUS"; }
fail() { say "FEHLER: $1" "ERROR: $2"; exit 1; }
has()  { case ",$PARTS," in *",$1,"*) return 0 ;; esac; return 1; }

start_app() {
    [ "$APP_STOPPED" = 1 ] || return 0
    if docker start "$APP" >/dev/null; then
        APP_STOPPED=0
        say "Paperless läuft wieder." "Paperless is running again."
    else
        say "ACHTUNG: Paperless konnte nicht gestartet werden. Bitte im Container Manager starten." \
            "WARNING: Paperless could not be started. Please start it in Container Manager."
        return 1
    fi
}

cleanup() {
    local code=$?
    trap - EXIT
    set +e
    [ "$TEST_RUNNING" = 1 ] && docker rm -f -v "$TEST" >/dev/null 2>&1
    start_app || code=1
    if [ "$DONE" = 1 ] && [ "$code" = 0 ]; then
        say "ERGEBNIS: ERFOLGREICH - Backup liegt in $BACKUP" "RESULT: SUCCESS - backup stored in $BACKUP"
        printf '%s|ok|%s\n' "$RUN_ID" "$BACKUP" > "$RESULT"
    else
        [ "$code" = 0 ] && code=1
        say "ERGEBNIS: FEHLGESCHLAGEN. Dieses Backup nicht verwenden." "RESULT: FAILED. Do not use this backup."
        printf '%s|failed|\n' "$RUN_ID" > "$RESULT"
    fi
    exit "$code"
}

# --- Preparation --------------------------------------------------------------
if command -v flock >/dev/null 2>&1; then
    exec 9>"$HERE/.lock"
    flock -n 9 || { t "Es läuft bereits ein Backup." "A backup is already running."; echo "$STEP"; exit 1; }
fi
printf '# %s\n' "$RUN_ID" > "$STATUS"
: > "$RESULT"
chmod 644 "$STATUS"
trap cleanup EXIT
trap 'exit 130' INT TERM HUP
say "Backup gestartet, Auswahl: $PARTS" "Backup started, selection: $PARTS"

COUNT=0
IFS=, read -ra LIST <<< "$PARTS"
for p in "${LIST[@]}"; do
    case "$p" in
        database|documents|data|config) COUNT=$((COUNT+1)) ;;
        *) fail "Unbekannter Teil: $p" "Unknown part: $p" ;;
    esac
done
[ "$COUNT" -gt 0 ] || fail "Nichts ausgewählt" "Nothing selected"
COMPLETE=no
if has database && has documents && has data && has config; then COMPLETE=yes; fi

command -v docker >/dev/null || fail "docker nicht gefunden" "docker not found"
docker info >/dev/null 2>&1 || fail "Kein Zugriff auf Docker. Das Skript muss als root laufen." "No access to Docker. The script must run as root."
for c in "$APP" "$DB"; do
    [ "$(docker inspect -f '{{.State.Running}}' "$c" 2>/dev/null)" = true ] || fail "Container $c läuft nicht" "Container $c is not running"
done

mount_of() { docker inspect -f "{{range .Mounts}}{{if eq .Destination \"$1\"}}{{.Source}}{{end}}{{end}}" "$APP"; }
MEDIA="$(mount_of /usr/src/paperless/media)"
DATA="$(mount_of /usr/src/paperless/data)"
COMPOSE="$(docker inspect -f '{{index .Config.Labels "com.docker.compose.project.config_files"}}' "$APP")"
VERSION="$(docker inspect -f '{{index .Config.Labels "org.opencontainers.image.version"}}' "$APP")"
DB_IMAGE="$(docker inspect -f '{{.Image}}' "$DB")"
SOURCES=()
if has documents; then
    [ -d "$MEDIA/documents/originals" ] || fail "Dokumentordner nicht gefunden: $MEDIA" "Document folder not found: $MEDIA"
    SOURCES+=("$MEDIA")
fi
if has data; then
    [ -d "$DATA" ] || fail "Datenordner nicht gefunden: $DATA" "Data folder not found: $DATA"
    SOURCES+=("$DATA")
fi
if has config; then
    [ -f "$COMPOSE" ] || fail "Compose-Datei nicht gefunden: $COMPOSE" "Compose file not found: $COMPOSE"
fi

mkdir -p "$TARGET"
NEEDED=0
[ "${#SOURCES[@]}" = 0 ] || NEEDED="$(du -sk "${SOURCES[@]}" | awk '{s+=$1} END {print s}')"
FREE="$(df -Pk "$TARGET" | awk 'NR==2 {print $4}')"
[ "$FREE" -gt $((NEEDED + RESERVE_KB)) ] || fail \
    "Zu wenig Platz: $((FREE/1048576)) GB frei, $((NEEDED/1048576)) GB plus Reserve nötig" \
    "Not enough space: $((FREE/1048576)) GB free, $((NEEDED/1048576)) GB plus reserve needed"
mkdir "$BACKUP"
say "Paperless $VERSION" "Paperless $VERSION"

live_sql() { docker exec -i "$DB" sh -c 'exec psql -X -At -F "|" -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "${POSTGRES_DB:-$POSTGRES_USER}"'; }
# Row count of every table, to compare the original with the restored database
COUNT_SQL="select table_name, (xpath('/row/c/text()', query_to_xml(format('select count(*) as c from %I.%I', table_schema, table_name), false, true, '')))[1]::text from information_schema.tables where table_schema='public' and table_type='BASE TABLE' order by 1"
FILES_SQL="select 'originals', coalesce(checksum,''), coalesce(filename,'') from documents_document union all select 'archive', coalesce(archive_checksum,''), archive_filename from documents_document where archive_filename is not null"

# --- Save ---------------------------------------------------------------------
# The configuration alone does not need a consistent state, so no stop for it
if has database || has documents || has data; then
    say "Paperless wird gestoppt" "Stopping Paperless"
    APP_STOPPED=1
    docker stop -t 60 "$APP" >/dev/null
fi
if has database; then
    say "Datenbank wird gesichert" "Saving the database"
    docker exec "$DB" sh -c 'exec pg_dump -Fc -U "$POSTGRES_USER" "${POSTGRES_DB:-$POSTGRES_USER}"' > "$BACKUP/database.dump"
    printf '%s\n' "$COUNT_SQL" | live_sql > "$BACKUP/row-counts-original.txt"
    { [ -s "$BACKUP/database.dump" ] && [ -s "$BACKUP/row-counts-original.txt" ]; } || fail "Datenbank-Dump ist leer" "Database dump is empty"
fi
if has documents; then
    say "Dokumente werden kopiert" "Copying documents"
    printf '%s\n' "$FILES_SQL" | live_sql > "$BACKUP/file-list.txt"
    cp -a "$MEDIA" "$BACKUP/media"
fi
if has data; then
    say "Paperless-Daten werden kopiert" "Copying Paperless data"
    cp -a "$DATA" "$BACKUP/data"
fi
if has config; then
    say "Konfiguration wird kopiert" "Copying configuration"
    cp -a "$COMPOSE" "$BACKUP/compose.yaml"
    if [ -f "$(dirname "$COMPOSE")/.env" ]; then cp -a "$(dirname "$COMPOSE")/.env" "$BACKUP/env.txt"; fi
fi
printf 'paperless=%s\nimage=%s\ndatabase_image=%s\nparts=%s\ncomplete=%s\n' \
    "$VERSION" "$(docker inspect -f '{{.Image}}' "$APP")" "$DB_IMAGE" "$PARTS" "$COMPLETE" > "$BACKUP/backup-info.txt"
start_app

# --- Verify (Paperless is already running again) ------------------------------
if has database; then
    say "Prüfung: Datenbank wird testweise wiederhergestellt" "Check: test restore of the database"
    TEST_RUNNING=1
    docker run -d --name "$TEST" --network none --memory 512m -e POSTGRES_PASSWORD=only-for-this-test "$DB_IMAGE" >/dev/null
    ready=0
    for _ in $(seq 1 90); do
        if docker exec "$TEST" pg_isready -q -h 127.0.0.1 -U postgres; then ready=1; break; fi
        sleep 1
    done
    [ "$ready" = 1 ] || fail "Test-Datenbank startet nicht" "Test database does not start"
    docker exec "$TEST" createdb -U postgres restoretest
    docker exec -i "$TEST" pg_restore -U postgres -d restoretest --no-owner --no-acl --exit-on-error < "$BACKUP/database.dump"
    printf '%s\n' "$COUNT_SQL" | docker exec -i "$TEST" psql -X -At -F '|' -v ON_ERROR_STOP=1 -U postgres -d restoretest > "$BACKUP/row-counts-restored.txt"
    cmp -s "$BACKUP/row-counts-original.txt" "$BACKUP/row-counts-restored.txt" || fail \
        "Wiederhergestellte Datenbank weicht vom Original ab" "The restored database differs from the original"
    n="$(wc -l < "$BACKUP/row-counts-original.txt" | tr -d ' ')"
    say "Datenbank vollständig wiederherstellbar ($n Tabellen verglichen)" "Database can be fully restored ($n tables compared)"
fi
if has documents; then
    say "Prüfung: Dokumente werden mit den Prüfsummen verglichen" "Check: comparing documents with their checksums"
    good=0; bad=0; originals=0
    : > "$BACKUP/bad-files.txt"
    while IFS='|' read -r kind sum file; do
        if [ "$kind" = originals ]; then originals=$((originals+1)); fi
        path="$BACKUP/media/documents/$kind/$file"
        actual=""
        if [ -n "$file" ] && [ -f "$path" ]; then
            case ${#sum} in
                32) actual="$(md5sum < "$path")" ;;
                64) actual="$(sha256sum < "$path")" ;;
            esac
        fi
        if [ -n "$sum" ] && [ "${actual%% *}" = "$sum" ]; then
            good=$((good+1))
        else
            bad=$((bad+1))
            printf '%s/%s\n' "$kind" "$file" >> "$BACKUP/bad-files.txt"
        fi
    done < "$BACKUP/file-list.txt"
    [ "$originals" -gt 0 ] || fail "In der Datenbank stehen keine Dokumente" "The database contains no documents"
    [ "$bad" = 0 ] || fail "$bad Dateien fehlen oder weichen ab, $good sind in Ordnung. Liste: bad-files.txt im Backup" \
        "$bad files are missing or differ, $good are fine. List: bad-files.txt in the backup"
    say "$originals Dokumente, $good Dateien geprüft, alle in Ordnung" "$originals documents, $good files checked, all fine"
fi
if has config; then
    cmp -s "$COMPOSE" "$BACKUP/compose.yaml" || fail "Kopie der Compose-Datei weicht ab" "Copy of the compose file differs"
fi
if [ "$COMPLETE" = no ]; then
    say "Hinweis: Teil-Backup, enthalten ist nur: $PARTS" "Note: partial backup, it only contains: $PARTS"
fi

DONE=1
