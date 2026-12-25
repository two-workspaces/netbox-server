# NetBox from its community image (Ubuntu, Granian), pinned to a release.
# The wrapper runs the web server and the background worker in one container, because both
# need the uploaded scripts and Railway volumes can't be shared between services. It also
# creates the first administrator before the site opens and shows a page that says what to
# fix instead of restarting in a loop.
FROM netboxcommunity/netbox:v4.7.8-5.1.2

COPY railway/ /usr/local/share/railway/
# Read after the image's own configuration.py; the last file wins.
COPY railway/zz_railway.py /etc/netbox/config/zz_railway.py
COPY railway/railway_wsgi.py /opt/netbox/netbox/netbox/railway_wsgi.py

# entrypoint.sh does the steps of the image's own two scripts with their results checked, so
# the build stops when a new version changes them: compare before bumping.
RUN set -eu; \
    echo "2ee05cdcc62e09f97528365e7ff110b2012240bf1124693772fd793eda6f0f82  /opt/netbox/docker-entrypoint.sh" | sha256sum -c -; \
    echo "88a6e12b6a73bd478156966bfca002e162d26252f61a6b352151cb064fd6f7dd  /opt/netbox/launch-netbox.sh" | sha256sum -c -; \
    chmod 0755 /usr/local/share/railway/entrypoint.sh; \
    chmod 0644 /etc/netbox/config/zz_railway.py /opt/netbox/netbox/netbox/railway_wsgi.py; \
    bash -n /usr/local/share/railway/entrypoint.sh; \
    test -s /usr/local/share/railway/schema.sql; \
    for f in /usr/local/share/railway/*.py; do python3 -c "import ast,sys; ast.parse(open(sys.argv[1]).read())" "$f"; done

# Two malloc arenas instead of one per thread: less fragmentation on a small service.
ENV MALLOC_ARENA_MAX=2 PYTHONUNBUFFERED=1 PORT=8080
EXPOSE 8080
ENTRYPOINT ["/usr/bin/tini", "--", "/usr/local/share/railway/entrypoint.sh"]
CMD []
