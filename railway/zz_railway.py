"""Railway settings, loaded after the image's configuration.py (the last file wins)."""
import os

from netbox.configuration.configuration import DATABASES

# Railway ends TLS at its edge, and NetBox already trusts X-Forwarded-Proto.
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True

# Everything people upload lives on the volume. The web server and the worker share it.
MEDIA_ROOT = os.environ.get('MEDIA_ROOT') or '/data/media'
SCRIPTS_ROOT = os.environ.get('SCRIPTS_ROOT') or '/data/scripts'
REPORTS_ROOT = os.environ.get('REPORTS_ROOT') or '/data/reports'

# The pool tests a connection before it hands it out, and dead ones are noticed within about
# a minute, so NetBox carries on by itself after Postgres is redeployed.
_db = DATABASES['default']
_db['CONN_HEALTH_CHECKS'] = True
_db['OPTIONS'].update({
    'connect_timeout': 10,
    'keepalives': 1,
    'keepalives_idle': 30,
    'keepalives_interval': 10,
    'keepalives_count': 3,
})
if _db['OPTIONS'].get('pool') is True:
    # psycopg keeps four connections open per process by default; one is enough at rest.
    _db['OPTIONS']['pool'] = {'min_size': 1, 'max_size': 8, 'timeout': 15}

# Sign-ins, good and bad, and errors, in the deploy log.
LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {'plain': {'format': '%(levelname)s %(name)s: %(message)s'}},
    'handlers': {'console': {'class': 'logging.StreamHandler', 'formatter': 'plain'}},
    'loggers': {
        'netbox.auth.login': {'handlers': ['console'], 'level': 'INFO', 'propagate': False},
        'django.request': {'handlers': ['console'], 'level': 'ERROR', 'propagate': False},
    },
}
