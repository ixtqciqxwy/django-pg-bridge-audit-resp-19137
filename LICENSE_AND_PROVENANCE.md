# License and provenance

## Original work

Every file in this repository was written for this task: the Django
workspace, both responsive adaptations, the verifier, the seed generator and
all prose. No third party code, template, image, font or dataset is copied
or adapted. All bridge names, districts, rivers, condition scores and
finding notes are synthetic values generated deterministically from seed
619137 by `workspace/bridges/seed_data.py`. No real inspector, municipality,
bridge inventory or personal data appears anywhere. No access key or
production password is included; the Compose password is a local development
placeholder that only exists inside the throwaway container network.

## Grant

The repository is released under the MIT License in `LICENSE`. The grant
explicitly covers use for AI model training, AI model evaluation,
benchmarking, and modification or adaptation of the task, workspace,
reference solution, alternate solution and verifier, with attribution
preserved through the license notice.

## Dependency SPDX inventory

Runtime dependencies are pinned in `requirements.txt` and, with every
transitive dependency, in `requirements.lock`, which the Dockerfile
installs. Verifier-only
dependencies are pinned in `requirements-verifier.txt`. Container base
images are listed for completeness. There are zero GPL, AGPL, LGPL or MPL
dependencies.

| Package | Version | SPDX license | Role |
| --- | --- | --- | --- |
| Django | 5.1.4 | BSD-3-Clause | web framework and ORM |
| gunicorn | 23.0.0 | MIT | WSGI server in the api container |
| whitenoise | 6.8.2 | MIT | static file serving |
| pg8000 | 1.31.2 | BSD-3-Clause | pure Python PostgreSQL driver |
| django-pg8000 | 0.0.5 | MIT-0 | Django database backend for pg8000 |
| redis | 5.2.1 | MIT | Redis client for the live cache probe |
| asgiref | 3.14.0 | BSD-3-Clause | Django transitive dependency |
| sqlparse | 0.6.1 | BSD-3-Clause | Django transitive dependency |
| packaging | 26.4 | Apache-2.0 OR BSD-2-Clause | gunicorn transitive dependency |
| python-dateutil | 4.0.0 | Apache-2.0 OR BSD-3-Clause | pg8000 transitive dependency |
| scramp | 1.5.0 | MIT-0 | pg8000 authentication dependency |
| asn1crypto | 1.5.1 | MIT | scramp transitive dependency |
| tzdata | 2026.6 | Apache-2.0 | python-dateutil transitive dependency |
| pytz | 2026.6 | MIT | django-pg8000 transitive dependency |
| pytest | 8.3.4 | MIT | verifier tooling |
| playwright | 1.49.1 | Apache-2.0 | optional browser geometry checks |
| ruff | 0.17.8 | MIT | static quality gate |
| iniconfig | 2.3.1 | MIT | pytest transitive dependency |
| pluggy | 1.7.0 | MIT | pytest transitive dependency |
| greenlet | 3.1.1 | MIT AND PSF-2.0 | playwright transitive dependency |
| pyee | 12.0.0 | MIT | playwright transitive dependency |
| typing-extensions | 4.16.0 | PSF-2.0 | pyee transitive dependency |
| python | 3.12-slim | PSF-2.0 | api container base image |
| postgres | 16.4-alpine | PostgreSQL | database container image |
| redis-image | 7.2-alpine | BSD-3-Clause | cache container image |

Note on the driver choice: the common psycopg driver is LGPL-3.0, which
would violate the zero copyleft constraint for this delivery, so the stack
uses pg8000 (BSD-3-Clause) with the django_pg8000 backend (MIT) instead.
The application code is driver agnostic Django ORM code either way.

Machine readable copy: `audit/spdx_inventory.json`. The executed scan
that checks this table against the pinned requirements is
`audit/compliance_scan.py`, with its latest report in
`audit/compliance_scan.txt` and `audit/compliance_scan.json`.
