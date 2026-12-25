#!/bin/bash
# Runs NetBox on Railway: checks, migrations, the administrator, then the web server and the
# background worker side by side. Starts as root only to prepare the volume; everything else
# runs as the image's netbox user. A problem that needs a fix shows a page on $PORT.
set -uo pipefail
umask 002
cd /opt/netbox/netbox || exit 1

R=/usr/local/share/railway
export PORT="${PORT:-8080}" HOME=/tmp
NOTICE_PID='' NOTICE_TEXT='' WEB_PID='' WORKER_PID=''

log() { echo "railway: $*"; }
as_app() { setpriv --reuid=999 --regid=0 --clear-groups "$@"; }

stop_notice() {
  [ -n "$NOTICE_PID" ] || return 0
  kill "$NOTICE_PID" 2>/dev/null
  wait "$NOTICE_PID" 2>/dev/null
  NOTICE_PID='' NOTICE_TEXT=''
}

# show_notice "TITLE<newline>BODY": the page in the background while this script keeps trying
show_notice() {
  if [ "$NOTICE_TEXT" = "$1" ] && kill -0 "$NOTICE_PID" 2>/dev/null; then return 0; fi
  stop_notice
  as_app python3 "$R/notice.py" "$PORT" "$(head -n 1 <<<"$1")" "$(tail -n +2 <<<"$1")" &
  NOTICE_PID=$! NOTICE_TEXT="$1"
}

# notice "TITLE<newline>BODY": stay on the page until a variable changes and redeploys
notice() {
  log "stopped: $1"
  stop_notice
  exec setpriv --reuid=999 --regid=0 --clear-groups \
    python3 "$R/notice.py" "$PORT" "$(head -n 1 <<<"$1")" "$(tail -n +2 <<<"$1")"
}

on_term() {
  trap '' TERM INT
  log 'stopping: open requests and the running job may finish'
  stop_notice
  [ -n "$WEB_PID" ] && kill -TERM "$WEB_PID" 2>/dev/null
  if [ -n "$WORKER_PID" ]; then
    touch /tmp/stopping
    pkill -TERM -o -f 'python3 .*railway/worker.py' 2>/dev/null
  fi
  wait
  exit 0
}
trap on_term TERM INT

# --- memory. Some Railway machines have no memory.max and start with about half their limit
# visible as MemTotal, so without the file only a rough guess is possible.
limit=$(cat /sys/fs/cgroup/memory.max 2>/dev/null || echo max)
if [[ "$limit" =~ ^[0-9]+$ ]]; then
  mem_mb=$((limit / 1048576)); seen="limit ${mem_mb} MB"; exact=1
else
  mem_mb=$(($(awk '/^MemTotal/ {print $2}' /proc/meminfo) / 1024)); seen="no limit file, ${mem_mb} MB visible"; exact=0
fi
floor="${NETBOX_MIN_MEMORY_MB:-900}"
if [ $exact = 1 ] && [ "$mem_mb" -lt "$floor" ]; then
  notice "not enough memory
This service has ${mem_mb} MB of memory and NetBox needs at least ${floor} MB.
Raise the limit in the service's settings, then redeploy."
fi

out=$(python3 "$R/check.py" vars 2>&1) || notice "$out"

# --- volume
if ! grep -q ' /data ' /proc/mounts; then
  notice "no volume is attached
NetBox keeps uploaded images, files and scripts at /data. Without a volume there, the next deploy would delete them.
Attach a volume to this service with the mount path /data, then redeploy."
fi
for d in media scripts reports railway; do
  mkdir -p "/data/$d"
  [ "$(stat -c %u "/data/$d")" = 999 ] || chown -R 999:0 "/data/$d"
done
[ -e /data/scripts/__init__.py ] || as_app touch /data/scripts/__init__.py
if ! as_app touch /data/railway/.write-test 2>/dev/null; then
  notice "the volume is not writable
NetBox could not write to /data. The volume may be full: make it larger in its settings, then redeploy."
fi
rm -f /data/railway/.write-test

# --- Postgres and Redis often start alongside NetBox: a few quiet tries, then the page
wait_for() {
  local out rc tries=0
  while :; do
    out=$(as_app python3 "$R/check.py" "$1" 2>&1); rc=$?
    [ $rc = 0 ] && return 0
    [ $rc = 2 ] && notice "$out"
    tries=$((tries + 1))
    if [ $tries = 1 ] || [ $((tries % 20)) = 0 ]; then log "$(tr '\n' ' ' <<<"$out")"; fi
    [ $tries -ge 6 ] && show_notice "$out"
    if [ $tries -lt 12 ]; then sleep 5 & else sleep 15 & fi
    wait $!
  done
}
wait_for db
wait_for redis
stop_notice
log "Postgres and Redis answer; memory: $seen"

# --- the steps of the image's docker-entrypoint.sh. The version is written down once all of
# them are done, so an interrupted upgrade runs them again.
step() {
  log "$1"; shift
  # a subshell, so that wait returns the status of the whole pipe and not of tee
  (as_app python3 manage.py "$@" 2>&1 | { grep -v '^🧬' || true; } | tee /tmp/step.log) &
  wait $!
  local rc=$?
  [ $rc = 0 ] || notice "setting up the database failed
The step \"manage.py $*\" stopped with: $(grep -v '^ ' /tmp/step.log | tail -n 2 | tr '\n' ' ')
The deploy log has the full output. A redeploy tries again."
}
version=$(sha256sum /opt/netbox/netbox/release.yaml | cut -c1-16)
if as_app python3 "$R/schema.py"; then
  log 'first start: loaded the empty database'
  echo "$version" >/data/railway/version
elif [ $? != 3 ]; then
  log 'the prepared database could not be loaded; running the migrations instead'
fi
if [ "$(cat /data/railway/version 2>/dev/null)" != "$version" ] || ! as_app python3 manage.py migrate --check >/dev/null 2>&1; then
  step 'applying database migrations (a first start takes a few minutes)' migrate --no-input
  step 'tracing cable paths' trace_paths --no-input
  step 'removing stale content types' remove_stale_contenttypes --no-input
  step 'removing expired sessions' clearsessions
  step 'building the search index' reindex --lazy
  echo "$version" >/data/railway/version
fi
as_app python3 "$R/admin.py" 2>&1 | { grep -v '^🧬' || true; }
[ "${PIPESTATUS[0]}" = 0 ] || notice "the administrator account could not be prepared
The deploy log says why. A redeploy tries again."

# --- background worker: scripts, webhooks, imports, daily clean-up. It restarts by itself,
# and when memory runs out the kernel picks it before the web server.
worker() {
  echo 500 >/proc/self/oom_score_adj 2>/dev/null
  while [ ! -e /tmp/stopping ]; do
    # not a plain pipe: a killed worker leaves children behind that would keep the pipe open
    as_app python3 "$R/worker.py" > >(grep --line-buffered -v '^🧬') 2>&1 &
    wait $!
    pkill -KILL -f 'python3 .*railway/worker.py' 2>/dev/null
    [ -e /tmp/stopping ] && break
    log "the background worker stopped; starting it again in 5 seconds"
    sleep 5
  done
}
rm -f /tmp/stopping
worker &
WORKER_PID=$!

# --- web server. A process holds a whole copy of NetBox, so the count follows the memory.
# Each thread can be building a large page, so a small service gets fewer of those too.
if [ "$mem_mb" -lt 1500 ]; then procs=1 threads=2; else procs=2 threads=4; fi
export GRANIAN_WORKERS="${GRANIAN_WORKERS:-$procs}" GRANIAN_BLOCKING_THREADS="${GRANIAN_BLOCKING_THREADS:-$threads}"
log "starting NetBox on port $PORT with $GRANIAN_WORKERS web process(es)"
as_app granian --host '::' --port "$PORT" --interface wsgi --no-ws --respawn-failed-workers --loop uvloop \
  --log --log-level info --access-log --working-dir /opt/netbox/netbox/ \
  --static-path-route /static --static-path-mount /opt/netbox/netbox/static/ --static-path-dir-to-file index.html \
  --pid-file /tmp/granian.pid netbox.railway_wsgi:application &
WEB_PID=$!
wait "$WEB_PID"
rc=$?
log "the web server stopped with code $rc"
touch /tmp/stopping
pkill -TERM -o -f 'python3 .*railway/worker.py' 2>/dev/null
exit "${rc/#0/1}"
