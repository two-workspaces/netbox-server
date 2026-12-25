#!/bin/bash
# Writes railway/schema.sql: an empty NetBox database, made by NetBox's own migrations.
# Those 700 migrations take minutes and about 1 GB of memory, too much for a small service,
# so a first start loads this file instead. The workflow runs this before every image build.
set -euo pipefail
cd "$(dirname "$0")"
export MSYS_NO_PATHCONV=1
image=$(awk '/^FROM/ {print $2}' Dockerfile)
pg=netbox-schema-pg
cleanup() { docker rm -f $pg >/dev/null 2>&1 || true; docker network rm $pg >/dev/null 2>&1 || true; }
trap cleanup EXIT
cleanup
docker network create $pg >/dev/null
docker run -d --name $pg --network $pg -e POSTGRES_USER=netbox -e POSTGRES_PASSWORD=schema -e POSTGRES_DB=netbox \
  postgres:17.12-alpine -c fsync=off >/dev/null
until docker exec $pg pg_isready -q -h 127.0.0.1 -U netbox; do sleep 1; done
docker run --rm --network $pg -e DB_HOST=$pg -e DB_NAME=netbox -e DB_USER=netbox -e DB_PASSWORD=schema \
  -e SECRET_KEY="$(printf 'x%.0s' {1..50})" --entrypoint python3 "$image" manage.py migrate --no-input >/dev/null
# \restrict lines are for psql, and transaction_timeout exists only in Postgres 17 and later.
docker exec $pg pg_dump -U netbox --no-owner --no-privileges --inserts --rows-per-insert=500 netbox \
  | grep -v -e '^\\restrict' -e '^\\unrestrict' -e '^SET transaction_timeout' >railway/schema.sql
grep -q 'INSERT INTO public.django_migrations' railway/schema.sql
test "$(docker exec $pg psql -U netbox -tAc 'select count(*) from users_user')" = 0
echo "railway/schema.sql: $(wc -c <railway/schema.sql) bytes for $image"
