"""Shared helpers for the refactor safety net.

The suite is written against the *original* code and is the reference the
refactor must keep passing. It therefore imports only public app surfaces
(``dcp.models``, ``accounts.models``, ``dcp.urls``) and never anything from
inside ``dcp.views``, so it keeps working while that module is split.

Everything that could drift between runs is pinned here:

* the clock (``time_machine`` at ``FROZEN_NOW``),
* ``random`` (module level seed; the app also seeds its own generator),
* UUIDs (normalised in the database dump instead of patched, so the suite does
  not depend on where ``uuid4`` is imported),
* CSRF tokens and session cookies (normalised out of the HTML snapshot).
"""

from __future__ import annotations

import hashlib
import json
import os
import random
import re
import zoneinfo
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import time_machine
from django.apps import apps
from django.contrib.messages import get_messages
from django.test import Client

# 2026-12-25 10:00 Africa/Cairo is inside shift A-1 (08:00-16:00) of the
# rotation that starts 2026-12-21 08:00.  Keeping the clock inside a shift is
# what makes the shift-guard and "current shift" screens behave like production.
FROZEN_NOW = datetime(2026, 12, 25, 10, 0, 0, tzinfo=zoneinfo.ZoneInfo("Africa/Cairo"))
FROZEN_TODAY = date(2026, 12, 25)
RANDOM_SEED = 20261225

TESTS_DIR = Path(__file__).resolve().parent
GOLDEN_DIR = TESTS_DIR / "golden"
SCREENSHOT_DIR = TESTS_DIR / "screenshots"
WRITE_GOLDEN = os.environ.get("QP_WRITE_GOLDEN") == "1"

APP_LABELS = ("dcp", "accounts")


def frozen_time():
    """Freeze the clock for the duration of the block."""
    return time_machine.travel(FROZEN_NOW, tick=False)


def seed_random():
    random.seed(RANDOM_SEED)


# ---------------------------------------------------------------------------
# Deterministic value normalisation
# ---------------------------------------------------------------------------

_CSRF_INPUT = re.compile(r'(name="csrfmiddlewaretoken" value=")[^"]*(")')
_UUID_HEX = re.compile(r"\b[0-9a-f]{32}\b")
# Password hashes carry a random salt per run; the algorithm and the fact that a
# hash exists is what matters for a code move.
# The warehouse-return batch key is uuid4().hex[:12]; it is random per run.
_BATCH_KEY = re.compile(r"(batch=|data-batch=\"|focus-batch-)([0-9a-f]{12})")
_CSRF_ATTR = re.compile(r'(data-csrf=")[^"]*(")')
# عدّاد الشات في الهيدر بيتغيّر مع كل صفحة بتتفتح في نفس الجلسة، فالصفحة اللي
# فيها العدّاد بتختلف من ترتيب الطلبات مش من الكود. بنثبّت الرقم نفسه.
_CHAT_BADGE = re.compile(r'(<span class="dcp-bell__badge">)[^<]*(</span>)')
_CSRF_JS = re.compile(r"(X-CSRFToken'?\s*:\s*')[^']*(')")
_CSRF_JS_DQ = re.compile(r'("X-CSRFToken"\s*:\s*")[^"]*(")')
_PASSWORD_HASH = re.compile(r"(?:md5|pbkdf2_[a-z0-9_]+|argon2[a-z0-9]*|bcrypt[a-z0-9_]*)\$[^\s\"']+")
_UUID_DASHED = re.compile(
    r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b"
)


def reset_sequences():
    """Make primary keys start from the same place on every database.

    PostgreSQL sequences are not transactional, so ids keep climbing from one
    test class to the next; a scenario URL that carries a pk then points at a
    different row and the golden comparison fails for a reason that has nothing
    to do with the code.  SQLite has no sequences, so this is a no-op there.
    """
    from django.apps import apps
    from django.core.management.color import no_style
    from django.db import connection

    models = list(apps.get_app_config("dcp").get_models()) + list(apps.get_app_config("accounts").get_models())
    statements = connection.ops.sequence_reset_sql(no_style(), models)
    with connection.cursor() as cursor:
        for statement in statements:
            cursor.execute(statement)


def normalize_text(text):
    """Strip the only two things that legitimately change between runs."""
    text = _CSRF_INPUT.sub(r"\1<CSRF>\2", text)
    text = _BATCH_KEY.sub(r"\1<batch>", text)
    text = _CSRF_ATTR.sub(r"\1<CSRF>\2", text)
    text = _CHAT_BADGE.sub(r"\1<chat>\2", text)
    text = _CSRF_JS.sub(r"\1<CSRF>\2", text)
    text = _CSRF_JS_DQ.sub(r"\1<CSRF>\2", text)
    text = _PASSWORD_HASH.sub("<password-hash>", text)
    text = _UUID_DASHED.sub("<uuid>", text)
    text = _UUID_HEX.sub("<uuid>", text)
    return text


def normalize_value(value):
    if isinstance(value, datetime):
        return value.astimezone(zoneinfo.ZoneInfo("UTC")).isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, (bytes, bytearray, memoryview)):
        return "sha256:" + hashlib.sha256(bytes(value)).hexdigest()
    if isinstance(value, str):
        if re.fullmatch(r"[0-9a-f]{12}", value):
            return "<batch>"
        return normalize_text(value)
    return value


def dump_db():
    """Every row of every app table, in primary-key order.

    This is the "table contents before and after" evidence the spec asks for:
    a POST scenario is only equal when the rows it wrote are equal too.
    """
    data = {}
    for model in sorted(apps.get_models(), key=lambda m: (m._meta.app_label, m.__name__)):
        if model._meta.app_label not in APP_LABELS:
            continue
        label = f"{model._meta.app_label}.{model.__name__}"
        rows = []
        for obj in model.objects.all().order_by("pk"):
            row = {}
            for field in model._meta.concrete_fields:
                row[field.name] = normalize_value(getattr(obj, field.attname))
            rows.append(row)
        data[label] = rows
    return data


def table_counts(dump=None):
    dump = dump if dump is not None else dump_db()
    return {label: len(rows) for label, rows in dump.items()}


# ---------------------------------------------------------------------------
# HTTP snapshots
# ---------------------------------------------------------------------------

def response_snapshot(response):
    """Status, redirect target, cookies set and the full body (HTML normalised)."""
    content = response.content
    content_type = response.headers.get("Content-Type", "")
    text = None
    if content_type.startswith("text/html") or content_type.startswith("application/json"):
        text = normalize_text(content.decode("utf-8", "replace"))
    snapshot = {
        "status": response.status_code,
        "content_type": content_type.split(";")[0],
        "location": response.headers.get("Location", ""),
        "cookies": sorted(response.cookies.keys()),
        # Hash the normalised text, so a fresh CSRF token does not look like a change.
        # Binary bodies (xlsx, pdf) carry build timestamps in their container, so
        # they are compared by content in tests/test_exports.py instead.
        "sha256": hashlib.sha256(text.encode("utf-8")).hexdigest() if text is not None else None,
        "length": len(content),
    }
    if text is not None:
        snapshot["body"] = text
    return snapshot


def post_snapshot(response, follow=True):
    """Snapshot a POST: status chain, messages and the resulting database."""
    chain = [str(item[0]) for item in getattr(response, "redirect_chain", [])]
    messages = [str(message) for message in get_messages(response.wsgi_request)]
    return {
        "status": response.status_code,
        "redirect_chain": chain,
        "messages": messages,
        "html_sha256": hashlib.sha256(response.content).hexdigest(),
        "body": normalize_text(response.content.decode("utf-8", "replace")),
        "db": dump_db(),
    }


def client_for(user=None, language=None, theme=None):
    client = Client()
    # A 500 is a recorded result, not a test-runner crash: the golden must show
    # the status the app really returns.
    client.raise_request_exception = False
    if language:
        client.cookies["django_language"] = language
    if user is not None:
        if theme and getattr(user, "theme", None) != theme:
            type(user).objects.filter(pk=user.pk).update(theme=theme)
            user.theme = theme
        client.force_login(user)
    return client


# ---------------------------------------------------------------------------
# Golden files
# ---------------------------------------------------------------------------

def golden_file(key, suffix=".json"):
    return GOLDEN_DIR / f"{key}{suffix}"


def store_or_compare(key, actual, suffix=".json"):
    """Write the golden when QP_WRITE_GOLDEN=1, otherwise assert equality."""
    path = golden_file(key, suffix)
    if WRITE_GOLDEN:
        path.parent.mkdir(parents=True, exist_ok=True)
        if suffix == ".json":
            path.write_text(
                json.dumps(actual, ensure_ascii=False, indent=1, sort_keys=True) + "\n",
                encoding="utf-8",
            )
        else:
            path.write_text(actual, encoding="utf-8")
        return None
    if os.environ.get("QP_DUMP"):
        import pathlib

        dump = pathlib.Path("/tmp/actual") / f"{key.replace('/', '_')}{suffix}"
        dump.parent.mkdir(parents=True, exist_ok=True)
        dump.write_text(
            json.dumps(actual, ensure_ascii=False, indent=1, sort_keys=True)
            if suffix == ".json" else actual,
            encoding="utf-8",
        )
    if not path.exists():
        raise AssertionError(f"missing golden {path} (run with QP_WRITE_GOLDEN=1 first)")
    if suffix == ".json":
        # Compare the JSON form on both sides: tuples and other non-JSON types in
        # the live value would otherwise never equal what was written to disk.
        actual = json.loads(json.dumps(actual, ensure_ascii=False, sort_keys=True, default=str))
        expected = json.loads(path.read_text(encoding="utf-8"))
        if expected != actual:
            raise AssertionError(_describe_diff(key, expected, actual))
        return None
    expected = path.read_text(encoding="utf-8")
    if expected != actual:
        raise AssertionError(_describe_diff(key, expected, actual))
    return None


def _describe_diff(key, expected, actual):
    if isinstance(expected, dict) and isinstance(actual, dict):
        problems = []
        for name in sorted(set(expected) | set(actual)):
            if name not in expected:
                problems.append(f"  + new key {name}")
            elif name not in actual:
                problems.append(f"  - missing key {name}")
            elif expected[name] != actual[name]:
                problems.append(f"  ~ {name}: {_short(expected[name])} -> {_short(actual[name])}")
            if len(problems) >= 25:
                problems.append("  ... (truncated)")
                break
        return f"{key} differs:\n" + "\n".join(problems)
    if isinstance(expected, str) and isinstance(actual, str):
        import difflib

        diff = list(
            difflib.unified_diff(
                expected.splitlines(), actual.splitlines(),
                fromfile="golden", tofile="actual", lineterm="", n=2,
            )
        )
        return f"{key} differs:\n" + "\n".join(diff[:80])
    return f"{key} differs:\n  expected {_short(expected)}\n  actual   {_short(actual)}"


def _short(value, limit=400):
    text = repr(value)
    return text if len(text) <= limit else text[:limit] + "..."


# ---------------------------------------------------------------------------
# Workbook / PDF digests
# ---------------------------------------------------------------------------

def workbook_digest(blob):
    """Cell values, number formats, fonts, fills, merges, sheet names, widths."""
    from openpyxl import load_workbook

    book = load_workbook(filename=_BytesIO(blob), data_only=True)
    digest = {"sheets": book.sheetnames, "book": []}
    for sheet in book.worksheets:
        rows = []
        for row in sheet.iter_rows():
            cells = []
            for cell in row:
                if cell.value is None and not cell.has_style:
                    cells.append(None)
                    continue
                font = cell.font
                fill = cell.fill
                cells.append({
                    "v": normalize_value(cell.value) if not isinstance(cell.value, (int, float, str)) else cell.value,
                    "nf": cell.number_format,
                    "b": bool(font.bold),
                    "sz": font.sz,
                    "color": _colour(font.color),
                    "fill": _colour(fill.fgColor) if fill is not None else None,
                    "align": [cell.alignment.horizontal, cell.alignment.vertical, bool(cell.alignment.wrap_text)],
                    "border": [bool(cell.border.left.style), bool(cell.border.right.style),
                               bool(cell.border.top.style), bool(cell.border.bottom.style)],
                })
            rows.append(cells)
        digest["book"].append({
            "title": sheet.title,
            "max_row": sheet.max_row,
            "max_column": sheet.max_column,
            "merges": sorted(str(rng) for rng in sheet.merged_cells.ranges),
            "widths": {key: dim.width for key, dim in sorted(sheet.column_dimensions.items())},
            "heights": {key: dim.height for key, dim in sorted(sheet.row_dimensions.items())},
            "freeze": sheet.freeze_panes,
            "rtl": bool(sheet.sheet_view.rightToLeft),
            "rows": rows,
        })
    return digest


def _colour(colour):
    """openpyxl colour -> plain string (it hands back Color/RGB objects)."""
    if colour is None:
        return None
    value = getattr(colour, "rgb", None)
    if value is None:
        value = getattr(colour, "indexed", None)
    if value is None:
        value = getattr(colour, "theme", None)
    return None if value is None else str(value)


def pdf_text(blob):
    """Extracted text of every page, form feeds turned into page markers."""
    import subprocess
    import tempfile

    with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as handle:
        handle.write(blob)
        path = handle.name
    try:
        out = subprocess.run(
            ["pdftotext", "-layout", path, "-"], capture_output=True, text=True, check=True
        )
        return out.stdout
    finally:
        os.unlink(path)


def pdf_page_hashes(blob):
    """sha256 of every page rendered at 100 dpi."""
    import subprocess
    import tempfile

    with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as handle:
        handle.write(blob)
        path = handle.name
    try:
        with tempfile.TemporaryDirectory() as outdir:
            subprocess.run(
                ["pdftoppm", "-r", "100", "-png", path, f"{outdir}/page"],
                capture_output=True, check=True,
            )
            return [
                hashlib.sha256(Path(name).read_bytes()).hexdigest()
                for name in sorted(Path(outdir).glob("page*.png"))
            ]
    finally:
        os.unlink(path)


class _BytesIO:
    """Tiny shim so openpyxl never needs a real file."""

    def __init__(self, blob):
        import io

        self._stream = io.BytesIO(blob)

    def __getattr__(self, name):
        return getattr(self._stream, name)


def diff_dumps(before, after):
    """Row-level difference between two ``dump_db()`` results, keyed by id."""
    result = {}
    for label in sorted(set(before) | set(after)):
        old = {row["id"]: row for row in before.get(label, [])}
        new = {row["id"]: row for row in after.get(label, [])}
        added = [new[key] for key in sorted(new) if key not in old]
        removed = [old[key] for key in sorted(old) if key not in new]
        changed = [
            {"id": key, "before": old[key], "after": new[key]}
            for key in sorted(set(old) & set(new))
            if old[key] != new[key]
        ]
        if added or removed or changed:
            result[label] = {"added": added, "removed": removed, "changed": changed}
    return result
