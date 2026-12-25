"""Refactor baseline collector.

Writes, into refactor_baseline/:
  urls.txt          every URL pattern: path, name, view function, kwargs
  views_names.txt   every module-level name in dcp.views with its kind
  models_names.txt  every module-level name in dcp.models with its kind
  models_fields.txt every model: db table, fields, and their types
  sqlmigrate/       `manage.py sqlmigrate` output for every project migration

Run with:  DJANGO_DEBUG=1 python refactor_baseline/collect_baseline.py
It only reads the URLconf and the app modules; it never touches a database.
"""

import os
import subprocess
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
OUT = BASE / "refactor_baseline"

sys.path.insert(0, str(BASE))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
os.environ.setdefault("DJANGO_DEBUG", "1")

import django  # noqa: E402

django.setup()

from django.urls import get_resolver  # noqa: E402
from django.urls.resolvers import URLPattern, URLResolver  # noqa: E402


def view_label(callback):
    if hasattr(callback, "view_class"):
        cls = callback.view_class
        return f"{cls.__module__}.{cls.__qualname__}"
    func = getattr(callback, "func", callback) if not hasattr(callback, "__qualname__") else callback
    module = getattr(func, "__module__", "")
    qual = getattr(func, "__qualname__", getattr(func, "__name__", repr(func)))
    return f"{module}.{qual}"


def walk(resolver, namespace=""):
    for pattern in resolver.url_patterns:
        if isinstance(pattern, URLResolver):
            ns = pattern.namespace or ""
            prefix = f"{namespace}:{ns}" if namespace and ns else (ns or namespace)
            yield from walk(pattern, prefix)
        elif isinstance(pattern, URLPattern):
            name = pattern.name or ""
            full = f"{namespace}:{name}" if namespace and name else name
            yield {
                "route": str(pattern.pattern),
                "name": full,
                "view": view_label(pattern.callback),
                "kwargs": pattern.default_args or {},
            }


def name_kind(obj):
    import inspect

    if inspect.isfunction(obj):
        return "function"
    if inspect.isclass(obj):
        return "class"
    if callable(obj):
        return f"callable:{type(obj).__name__}"
    return type(obj).__name__


def module_names(module):
    lines = []
    for name in sorted(dir(module)):
        if name.startswith("__"):
            continue
        obj = getattr(module, name)
        origin = getattr(obj, "__module__", "")
        where = "defined" if origin == module.__name__ else f"imported:{origin}"
        lines.append(f"{name}\t{name_kind(obj)}\t{where}")
    return lines


def main():
    import dcp.models as models_mod
    import dcp.views as views_mod

    OUT.mkdir(exist_ok=True)

    rows = list(walk(get_resolver()))
    with open(OUT / "urls.txt", "w", encoding="utf-8") as fh:
        fh.write("# route\tname\tview\tkwargs\n")
        for row in rows:
            kwargs = ""
            if row["kwargs"]:
                kwargs = " ".join(f"{k}={v!r}" for k, v in sorted(row["kwargs"].items()))
            fh.write(f"{row['route']}\t{row['name']}\t{row['view']}\t{kwargs}\n")

    with open(OUT / "views_names.txt", "w", encoding="utf-8") as fh:
        fh.write("# name\tkind\torigin\n")
        for line in module_names(views_mod):
            fh.write(line + "\n")

    with open(OUT / "models_names.txt", "w", encoding="utf-8") as fh:
        fh.write("# name\tkind\torigin\n")
        for line in module_names(models_mod):
            fh.write(line + "\n")

    from django.db.models import Model

    with open(OUT / "models_fields.txt", "w", encoding="utf-8") as fh:
        for name in sorted(dir(models_mod)):
            obj = getattr(models_mod, name)
            if not (isinstance(obj, type) and issubclass(obj, Model)) or obj.__module__ != models_mod.__name__:
                continue
            fh.write(f"## {name} table={obj._meta.db_table}\n")
            for field in obj._meta.concrete_fields:
                extra = ""
                if getattr(field, "db_column", None):
                    extra = f" db_column={field.db_column}"
                fh.write(
                    f"  {field.name}\t{field.get_internal_type()}"
                    f"\tattname={field.attname}{extra}\n"
                )

    sql_dir = OUT / "sqlmigrate"
    sql_dir.mkdir(exist_ok=True)
    from django.db.migrations.loader import MigrationLoader

    loader = MigrationLoader(None, ignore_no_migrations=True)
    for app_label in sorted({key[0] for key in loader.disk_migrations}):
        migrations = sorted(name for (app, name) in loader.disk_migrations if app == app_label)
        for name in migrations:
            proc = subprocess.run(
                [sys.executable, "manage.py", "sqlmigrate", app_label, name],
                cwd=str(BASE), capture_output=True, text=True,
                env={**os.environ, "DJANGO_DEBUG": "1"},
            )
            out = proc.stdout
            if proc.returncode != 0:
                out = "ERROR:\n" + proc.stderr
            (sql_dir / f"{app_label}.{name}.sql").write_text(out, encoding="utf-8")

    print(f"urls: {len(rows)}")
    print(f"views names: {sum(1 for _ in open(OUT / 'views_names.txt', encoding='utf-8')) - 1}")
    print(f"models names: {sum(1 for _ in open(OUT / 'models_names.txt', encoding='utf-8')) - 1}")
    print(f"sqlmigrate files: {len(list(sql_dir.glob('*.sql')))}")


if __name__ == "__main__":
    main()
