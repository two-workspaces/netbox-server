"""Creates the administrator from SUPERUSER_* before the site opens, without an API token.

Later starts leave the account alone, so a password changed in NetBox stays changed. Only a
new value in SUPERUSER_PASSWORD sets the password again, which helps when locked out. What
was applied last is remembered on the volume, as a hash."""
import json
import os
import sys

sys.path.insert(0, '/opt/netbox/netbox')
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'netbox.settings')

import django  # noqa: E402

django.setup()

from django.contrib.auth.hashers import check_password, make_password  # noqa: E402
from users.models import User  # noqa: E402

STATE = '/data/railway/admin.json'
name, password = os.environ['SUPERUSER_NAME'], os.environ['SUPERUSER_PASSWORD']

try:
    with open(STATE, encoding='utf-8') as f:
        applied = json.load(f)
except (OSError, ValueError):
    applied = {}

user = User.objects.filter(username=name).first()
known = applied.get('name') == name and check_password(password, applied.get('password', ''))
if user is None:
    User.objects.create_superuser(name, os.environ['SUPERUSER_EMAIL'], password)
    print(f'railway: created the administrator "{name}" with SUPERUSER_PASSWORD')
elif applied.get('name') == name and not known:
    user.set_password(password)
    user.is_active = user.is_superuser = True
    user.save()
    print(f'railway: SUPERUSER_PASSWORD changed, so the password of "{name}" was set to it')
if not known:
    with open(STATE + '.new', 'w', encoding='utf-8') as f:
        json.dump({'name': name, 'password': make_password(password)}, f)
    os.replace(STATE + '.new', STATE)
