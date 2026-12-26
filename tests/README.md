# Refactor safety net

Golden-snapshot tests written against the original code (commit `bf0cab4`).
They are the reference the refactor must keep passing.

```
DJANGO_SETTINGS_MODULE=tests.settings_test python manage.py test tests
```

| File | What it pins |
| --- | --- |
| `test_urls.py` | every scenario path resolves; every named route has a scenario |
| `test_get_snapshots.py` | every route × role × language × theme: status, redirect, cookies, full HTML (CSRF normalised) |
| `test_post_flows.py` | every write route: explicit payload, form replay and an empty submit; response + row-level DB diff |
| `test_exports.py` | Excel cell values/formats/merges/sheet names; PDF text and page images |
| `test_pwa_errors.py` | manifest, service worker, asset links, 403/404/500, CSRF failure, chat polling and unread badges |
| `visual_check.py` | screenshots of every page at 390px and 1366px, light and dark, compared pixel for pixel |

Recording a new baseline (only when the reference code itself changes):

```
QP_WRITE_GOLDEN=1 DJANGO_SETTINGS_MODULE=tests.settings_test python manage.py test tests
python tests/visual_check.py --write
```

Golden files live in `tests/golden/`. The clock, `random` and UUIDs are pinned in
`tests/support.py`; fixture data (one user per role, one per shift group, data for
every section) is in `tests/fixtures_data.py`.

## PostgreSQL

The suite has to pass on SQLite and on a local PostgreSQL. The server is a
micromamba environment, not a system service, so it has to be started again
after a sandbox restart:

```bash
~/bin/micromamba create -y -p ~/pg18 -c conda-forge postgresql=18   # once
export PATH=$HOME/pg18/bin:$PATH
initdb -D /tmp/qp-pgdata -U postgres --auth=trust -E UTF8           # once
pg_ctl -D /tmp/qp-pgdata -o "-p 5433 -k /tmp -c listen_addresses=127.0.0.1" -l /tmp/qp-pg.log start
createdb -h 127.0.0.1 -p 5433 -U postgres qualiphos                 # once
python manage.py test tests --settings=tests.settings_pg
```

Ids have to start from the same place on both engines: PostgreSQL sequences are
not rolled back with the test transaction, so `reset_sequences()` runs before
the fixtures and before each POST scenario. Without it every scenario URL that
carries a pk points at another row and returns 404.
