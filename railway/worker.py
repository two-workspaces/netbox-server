"""NetBox's background worker (manage.py rqworker), sharing memory with what it forks.

RQ forks one process for its scheduler and one per job. Python's garbage collector writes to
every object it visits, so each fork soon held its own copy of NetBox, about 250 MB. Objects
that exist before a fork are now left out of later collections, in the parent too, so the copy
stays shared.

It also uses plain database connections, closed before each fork. A connection pool doesn't
work in a forked process: after Postgres restarted, every job waited for it and failed."""
import gc
import os
import sys

sys.path.insert(0, '/opt/netbox/netbox')
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'netbox.settings')
os.environ['DB_POOL'] = 'false'


def before_fork():
    from django.db import connections
    connections.close_all()
    gc.collect()
    gc.freeze()


os.register_at_fork(before=before_fork)

from django.core.management import execute_from_command_line  # noqa: E402

execute_from_command_line(['manage.py', 'rqworker', 'high', 'default', 'low'])
