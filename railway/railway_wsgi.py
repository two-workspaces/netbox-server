"""NetBox's web application, with the API schema closed to visitors who aren't signed in.

NetBox lets anyone fetch /api/schema/. Building it takes many seconds of CPU, and the cached
copy is stored per address, so ?a=1, ?a=2 and so on would build it again and again."""
import threading

from netbox.granian import application  # noqa: F401, I001 - first, because it sets up Django

from drf_spectacular.views import SpectacularAPIView
from netbox.api.authentication import IsAuthenticatedOrLoginNotRequired

SpectacularAPIView.permission_classes = [IsAuthenticatedOrLoginNotRequired]


def give_memory_back():
    """A bulk import or a schema build leaves the process a few hundred MB larger for good,
    because freed memory stays with it. Return that memory once it is worth the effort."""
    import ctypes
    import gc
    import time

    def rss_mb():
        with open('/proc/self/statm') as f:
            return int(f.read().split()[1]) * 4 // 1024

    trim = ctypes.CDLL(None).malloc_trim
    time.sleep(20)
    gc.collect()
    gc.freeze()  # NetBox itself never becomes garbage, so later collections can skip it
    trim(0)
    settled = rss_mb()
    while True:
        time.sleep(10)
        if rss_mb() > settled + 40:
            gc.collect()
            trim(0)
            settled = rss_mb()


threading.Thread(target=give_memory_back, daemon=True).start()
