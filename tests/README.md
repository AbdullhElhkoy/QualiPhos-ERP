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
