"""Loads the empty NetBox database that make-schema.sh prepared, in one transaction, so an
interrupted start leaves nothing behind. Exit 0: loaded. Exit 3: the database already has
tables, or there is no file; NetBox's own migrations take over."""
import os
import sys

import psycopg

path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'schema.sql')
if not os.path.exists(path):
    sys.exit(3)
with psycopg.connect(
    host=os.environ['DB_HOST'], port=os.environ.get('DB_PORT') or 5432, dbname=os.environ['DB_NAME'],
    user=os.environ['DB_USER'], password=os.environ['DB_PASSWORD'], sslmode=os.environ.get('DB_SSLMODE') or 'prefer',
) as conn:
    # wait for another container that is still setting up the same database
    conn.execute('select pg_advisory_xact_lock(8080)')
    if conn.execute("select count(*) from pg_tables where schemaname = 'public'").fetchone()[0]:
        sys.exit(3)
    with open(path, encoding='utf-8') as f:
        conn.execute(f.read())
