"""Checks the wrapper runs before NetBox starts, without loading Django (that takes seconds
and fails with a traceback instead of a reason).

  check.py vars   exit 0, or 2 with "TITLE\\nBODY" for the notice page
  check.py db     exit 0, or 1/2 with "TITLE\\nBODY" (1 may fix itself: keep retrying)
  check.py redis  the same
"""
import os
import re
import sys

# Published in upstream's docker-compose files: anyone can read them.
SHIPPED = {
    'r(m)9nLGnz$(_q3N4z1k(EFsMCjjjzx08x9VhNVcfd%6RF#r!6DE@+V5Zk2X',
    'Qy+F=OTeGskWQ(wTMgjc+NPPlz6YwFXY=KHIIg=wpYXT&e(6u8',
}


def fail(code, title, body):
    print(title)
    print(body)
    sys.exit(code)


def env(name):
    return os.environ.get(name, '')


def check_vars():
    for name, effect in (
        ('SECRET_KEY', 'Changing it signs everyone out.'),
        ('API_TOKEN_PEPPER_1', 'Changing it makes every API token stop working.'),
    ):
        value = env(name)
        if value in SHIPPED:
            fail(2, f'{name} is a published example',
                 f'{name} is the example value from NetBox\'s documentation, which anyone can read.\n'
                 'Set a random value of 50 or more characters, then redeploy.')
        if len(value) < 50:
            fail(2, f'{name} is too short',
                 f'{name} has {len(value)} characters and NetBox needs at least 50. Restore the generated '
                 f'value or set a longer random one, then redeploy. {effect}')
    if not re.fullmatch(r'[\w.@+-]{1,150}', env('SUPERUSER_NAME')):
        fail(2, 'SUPERUSER_NAME is not a valid user name',
             f'SUPERUSER_NAME is "{env("SUPERUSER_NAME")}". Use letters, digits and @ . + - _ '
             '(for example admin), then redeploy.')
    if len(env('SUPERUSER_PASSWORD')) < 12:
        fail(2, 'SUPERUSER_PASSWORD is too short',
             f'SUPERUSER_PASSWORD has {len(env("SUPERUSER_PASSWORD"))} characters and needs at least 12. '
             'Restore the generated password or set a longer one, then redeploy.')
    if not re.fullmatch(r'[^@\s]+@[^@\s]+', env('SUPERUSER_EMAIL')):
        fail(2, 'SUPERUSER_EMAIL is not an email address',
             f'SUPERUSER_EMAIL is "{env("SUPERUSER_EMAIL")}". Set an address like you@example.com, then redeploy.')
    for name, service in (('DB_HOST', 'Postgres'), ('DB_NAME', 'Postgres'), ('DB_USER', 'Postgres'),
                          ('DB_PASSWORD', 'Postgres'), ('REDIS_HOST', 'Redis'), ('REDIS_PASSWORD', 'Redis')):
        if not env(name).strip():
            fail(2, f'{name} is empty',
                 f'{name} comes from the {service} service. Restore the value the template set, then redeploy.')
    for name in ('DB_PORT', 'REDIS_PORT', 'GRANIAN_WORKERS', 'GRANIAN_BLOCKING_THREADS'):
        if env(name) and not (env(name).isdigit() and 0 < int(env(name)) < 65536):
            fail(2, f'{name} is not a number', f'{name} is "{env(name)}". Set a number or remove it, then redeploy.')


def check_db():
    import psycopg
    try:
        conn = psycopg.connect(
            host=env('DB_HOST'), port=env('DB_PORT') or 5432, dbname=env('DB_NAME'), user=env('DB_USER'),
            password=env('DB_PASSWORD'), sslmode=env('DB_SSLMODE') or 'prefer', connect_timeout=10,
        )
        conn.execute('select 1')
        conn.close()
    except psycopg.Error as e:
        text = str(e).strip() or type(e).__name__
        said = text.splitlines()[-1]
        if 'password authentication failed' in text:
            fail(1, 'Postgres refused the password',
                 f'Postgres said: {said}\nDB_USER and DB_PASSWORD must be the ones Postgres was created with. '
                 'NetBox tries again every 15 seconds.')
        if 'does not exist' in text:
            fail(1, 'the database does not exist',
                 f'Postgres said: {said}\nCheck DB_NAME and DB_USER. NetBox tries again every 15 seconds.')
        fail(1, 'waiting for Postgres',
             f'Postgres does not answer at {env("DB_HOST")}: {said}\n'
             'If this stays, check that the Postgres service is running and that DB_HOST is its private address.')


def check_redis():
    import redis
    try:
        redis.Redis(
            host=env('REDIS_HOST'), port=int(env('REDIS_PORT') or 6379), password=env('REDIS_PASSWORD'),
            username=env('REDIS_USERNAME') or None, ssl=env('REDIS_SSL').lower() == 'true',
            socket_connect_timeout=10, socket_timeout=10,
        ).ping()
    except redis.AuthenticationError as e:
        fail(1, 'Redis refused the password',
             f'Redis said: {e}\nREDIS_PASSWORD must match the Redis service. NetBox tries again every 15 seconds.')
    except Exception as e:  # noqa: BLE001 - anything else means "not reachable yet"
        fail(1, 'waiting for Redis',
             f'Redis does not answer at {env("REDIS_HOST")}: {e}\n'
             'If this stays, check that the Redis service is running and that REDIS_HOST is its private address.')


if __name__ == '__main__':
    {'vars': check_vars, 'db': check_db, 'redis': check_redis}[sys.argv[1]]()
