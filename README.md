# Deploy and Host NetBox on Railway

[![Deploy on Railway](https://railway.com/button.svg)](https://railway.com/deploy/netbox-server?referralCode=sLjDXb&utm_medium=integration&utm_source=button&utm_campaign=netbox-server)

[NetBox](https://github.com/netbox-community/netbox) is the open-source record of a network: IP addresses and prefixes (IPAM), sites, racks, devices and cables (DCIM), circuits, VLANs, VPNs, virtual machines and who to call about them. Everything in it is also available through a REST API and GraphQL, so scripts and tools like Ansible can read from it. This template runs the NetBox community image, pinned to release 4.7.8, with Postgres and Redis.

## About Hosting NetBox

- **Yours from the first second.** The administrator is created with a generated password before the site opens. No API token exists until you make one, and visitors who aren't signed in see only the sign-in page and an empty API documentation page.
- **Background work included.** The worker runs next to the web server, so custom scripts, webhooks, bulk imports, data source syncs and the daily clean-up work without another service.
- **Quick first start.** The empty database is part of the image. NetBox's 700 setup migrations, which need about 1 GB of memory and several minutes, don't run on your service.
- **Uploads that stay.** Images, attached files and custom scripts are on a volume, and Postgres and Redis have one each. Both are reachable only inside the project.
- **A page instead of a crash loop.** If a variable is wrong, or Postgres or Redis doesn't answer, the domain says what to fix, and NetBox starts by itself once it answers.

## Common Use Cases

- Replacing the spreadsheet of IP addresses and VLANs
- Documenting racks, devices and cabling across offices and data centres
- One source that Ansible, Terraform and monitoring read their inventory from
- Tracking circuits, providers and contacts for a network team

## Dependencies for NetBox Hosting

- Postgres (included)
- Redis (included)

### Deployment Dependencies

- [NetBox on GitHub](https://github.com/netbox-community/netbox) and its [documentation](https://netboxlabs.com/docs/netbox/)
- [The community Docker image](https://github.com/netbox-community/netbox-docker)
- [Template source on GitHub](https://github.com/two-workspaces/netbox-server)

### Implementation Details

**Sign in.** Open the NetBox service's domain and sign in as `admin` with `SUPERUSER_PASSWORD` from the service's **Variables** tab. A password you change in NetBox stays changed. Giving the variable a new value sets it again, which helps if you are locked out. Add people under **Admin → Users**; there is no public sign-up. NetBox doesn't limit wrong passwords, so give everyone a strong one. The deploy log lists sign-ins and failed attempts.

**API.** Create a token under your user menu → **API Tokens**. Tokens depend on `API_TOKEN_PEPPER_1`: keep that value, because changing it makes every token stop working.

**Memory.** NetBox needs 1 GB; with less it shows a page that says so. Measured on a 1 GB service with 400 devices and 9,600 interfaces: up to 0.9 GB in use while six people worked at once, with Postgres at about 0.12 GB and Redis at 0.04 GB. A single request that creates thousands of objects can take half a minute. With 1.5 GB or more it runs two web processes instead of one and uses about 0.9 GB at rest; `GRANIAN_WORKERS=1` lowers that.

**Settings.** Most [variables of the community image](https://github.com/netbox-community/netbox-docker/blob/release/configuration/configuration.py) work here, for example `LOGIN_TIMEOUT`, `BANNER_LOGIN`, `CHANGELOG_RETENTION` and the `SOCIAL_AUTH_OIDC_…` group for single sign-on. `CENSUS_REPORTING_ENABLED` is off, so nothing is reported to NetBox's makers.

**Plugins.** They have to be installed in the image. Fork the template source, add the plugin with `uv pip install` in the `Dockerfile` and a file in `/etc/netbox/config/` that lists it in `PLUGINS`, then point the service at your image.

**Email.** Set `EMAIL_SERVER`, `EMAIL_PORT`, `EMAIL_USERNAME`, `EMAIL_PASSWORD`, `EMAIL_USE_TLS` and `EMAIL_FROM`. [Railway allows outbound SMTP on the Pro plan and up](https://docs.railway.com/networking/outbound-networking).

**Custom domain.** Add it to the NetBox service. Nothing else has to change.

**Backups.** Turn on [volume backups](https://docs.railway.com/volumes/backups) for the NetBox and Postgres volumes, and take one before you accept an update of this template.

## Why Deploy NetBox on Railway?

Railway gives NetBox an HTTPS address, keeps its databases on a private network and redeploys without losing data. There is no price per device or user: you pay for the memory and storage the three services use.

This is an independent community template, not affiliated with NetBox Labs or the NetBox project. The wrapper is MIT licensed; NetBox is licensed under Apache 2.0.
