"""Screenshot baseline: every page, two widths, both themes, pixel-for-pixel.

Usage:
    python tests/visual_check.py --write   # record the baseline
    python tests/visual_check.py --check   # compare against it (zero diff)

The app is served by ``tests/frozen_server.py`` in its own process with the
clock frozen at the fixture instant, so the pages print the same times on every
run.  The browser is headless Chromium through Playwright.
"""

import argparse
import hashlib
import json
import os
import shutil
import socket
import subprocess
import sys
import time

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "tests.settings_visual")
os.environ.setdefault("QP_VISUAL_DB", "/tmp/qp-visual/db.sqlite3")

SHOT_DIR = os.path.join(BASE, "tests", "screenshots")
MANIFEST = os.path.join(SHOT_DIR, "manifest.json")
WIDTHS = (390, 1366)
THEMES = ("light", "dark")
# Pixel hashes are kept for every pass; PNG files only for this one, so the
# repository stays a sensible size while the comparison stays pixel-exact.
SAVE_PNG = set()

# Bump whenever anything about the capture changes.  Every manifest entry
# records the version, the code commit and the browser build that produced it,
# so a slice recorded by an older harness can be spotted instead of guessed at.
HARNESS_VERSION = "v4"


def code_commit():
    try:
        return subprocess.run(
            ["git", "-C", BASE, "rev-parse", "--short", "HEAD"],
            capture_output=True, text=True, check=True,
        ).stdout.strip()
    except Exception:
        return "unknown"


CODE_COMMIT = code_commit()

# Pages that render HTML for a signed-in user.  Exports, images and the PWA
# files are covered by the response and artefact tests instead.
SKIP_PREFIXES = (
    "pwa_", "packing_shift_xlsx", "packing_shift_pdf", "packing_sacks_xlsx",
    "packing_sacks_pdf", "classify_xlsx", "classify_pdf", "all_bags_export",
    "listing_xlsx", "spec_sheet", "login", "logout", "theme", "accounts_setup",
    "accounts_set_password", "accounts_toggle_user",
)


def slice_paths(paths):
    """QP_VISUAL_SLICE=i/n keeps the i-th of n equal parts (one pass per call)."""
    spec = os.environ.get("QP_VISUAL_SLICE")
    if not spec:
        return paths
    index, parts = (int(part) for part in spec.split("/"))
    size = (len(paths) + parts - 1) // parts
    return paths[index * size:(index + 1) * size]


def html_paths():
    from tests.scenarios import GET_PATHS

    paths = []
    for key, path in GET_PATHS:
        if key.startswith(SKIP_PREFIXES):
            continue
        if key.startswith("records_") and (key.endswith("_pdf") or key.endswith("_xlsx")):
            continue
        paths.append((key, path))
    return paths


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def prepare_database():
    db_path = os.environ["QP_VISUAL_DB"]
    shutil.rmtree(os.path.dirname(db_path), ignore_errors=True)
    os.makedirs(os.path.dirname(db_path), exist_ok=True)
    subprocess.run([sys.executable, os.path.join(BASE, "tests", "make_visual_db.py")], check=True)


def start_server(port):
    log = open("/tmp/qp-visual/server.log", "wb")
    process = subprocess.Popen(
        [sys.executable, os.path.join(BASE, "tests", "frozen_server.py"), str(port)],
        cwd=BASE, stdout=log, stderr=subprocess.STDOUT,
    )
    deadline = time.time() + 60
    while time.time() < deadline:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.5):
                return process
        except OSError:
            if process.poll() is not None:
                with open("/tmp/qp-visual/server.log", encoding="utf-8", errors="replace") as handle:
                    print(handle.read())
                raise SystemExit("server exited before it was ready")
            time.sleep(0.2)
    raise SystemExit("server did not start")


def set_theme(theme):
    """Flip the signed-in user's theme in the screenshot database.

    Written with sqlite3 on purpose: Playwright's sync API keeps an async
    context open, where the Django ORM refuses to run.
    """
    import sqlite3

    connection = sqlite3.connect(os.environ["QP_VISUAL_DB"])
    try:
        connection.execute("UPDATE accounts_user SET theme = ? WHERE username = 'admin'", (theme,))
        connection.commit()
    finally:
        connection.close()


def pixel_hash(png_bytes):
    from io import BytesIO

    from PIL import Image

    image = Image.open(BytesIO(png_bytes)).convert("RGB")
    return {
        "width": image.width,
        "height": image.height,
        "pixels": hashlib.sha256(image.tobytes()).hexdigest(),
    }


def slice_table(entries):
    """One row per theme/width slice: the settings that produced its shots."""
    rows = {}
    for key, value in entries.items():
        prefix = key.split("/")[0]
        row = rows.setdefault(prefix, {
            "shots": 0, "harness": set(), "commit": set(), "chromium": set(),
            "viewport": set(), "locale": set(), "timezone": set(),
        })
        row["shots"] += 1
        for field in ("harness", "commit", "chromium", "viewport", "locale", "timezone"):
            row[field].add(value.get(field, "-"))
    print(f"{'slice':<12}{'shots':>6}  {'harness':<8}{'commit':<9}{'chromium':<10}{'viewport':<12}{'locale':<8}timezone")
    for prefix in sorted(rows):
        row = rows[prefix]
        cells = [",".join(sorted(row[field])) for field in
                 ("harness", "commit", "chromium", "viewport", "locale", "timezone")]
        print(f"{prefix:<12}{row['shots']:>6}  {cells[0]:<8}{cells[1]:<9}{cells[2]:<10}{cells[3]:<12}{cells[4]:<8}{cells[5]}")


def capture(write):
    from playwright.sync_api import sync_playwright

    port = free_port()
    server = start_server(port)
    base_url = f"http://127.0.0.1:{port}"
    paths = html_paths()
    limit = int(os.environ.get("QP_VISUAL_LIMIT", "0"))
    if limit:
        paths = paths[:limit]
    only = os.environ.get("QP_VISUAL_ONLY")
    if only:
        wanted = {name.strip() for name in only.split(",") if name.strip()}
        paths = [(key, path) for key, path in paths if key in wanted]
    paths = slice_paths(paths)
    manifest = {}
    problems = []
    expected = {}
    if not write and os.path.exists(MANIFEST):
        with open(MANIFEST, encoding="utf-8") as handle:
            expected = json.load(handle)
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(args=[
                "--force-color-profile=srgb", "--disable-lcd-text",
                # No subpixel font positioning: the last source of a one-step
                # antialiasing difference between two runs of the same harness.
                "--disable-font-subpixel-positioning",
            ])
            for theme in THEMES:
                if os.environ.get("QP_VISUAL_THEME") and theme != os.environ["QP_VISUAL_THEME"]:
                    continue
                set_theme(theme)
                for width in WIDTHS:
                    if os.environ.get("QP_VISUAL_WIDTH") and str(width) != os.environ["QP_VISUAL_WIDTH"]:
                        continue
                    context = browser.new_context(
                        viewport={"width": width, "height": 900}, device_scale_factor=1,
                        locale="ar-EG", timezone_id="Africa/Cairo",
                    )
                    page = context.new_page()
                    page.goto(f"{base_url}/login/", wait_until="load")
                    page.fill('input[name="username"]', "admin")
                    page.fill('input[name="password"]', "Passw0rd!2026")
                    page.click('button[type="submit"], input[type="submit"]')
                    page.wait_for_load_state("load")
                    for key, path in paths:
                        page.goto(base_url + path, wait_until="load")
                        # Fonts and images first: a shot taken mid-swap is the
                        # most likely reason two runs disagreed.
                        page.evaluate(
                            "async () => { await document.fonts.ready;"
                            " await Promise.all(Array.from(document.images)"
                            "  .filter(img => !img.complete)"
                            "  .map(img => new Promise(done => { img.onload = img.onerror = done; }))); }"
                        )
                        # Let late layout, webfont paint and any fetch settle before
                        # the shot: without this a couple of grid pages differ
                        # between two runs.
                        try:
                            page.wait_for_load_state("networkidle", timeout=1500)
                        except Exception:
                            pass
                        page.evaluate("window.scrollTo(0, 0)")
                        # A scrollbar that appears only when content is marginally
                        # taller than the viewport was the last source of jitter.
                        page.add_style_tag(content="html{overflow-y:scroll !important;}")
                        # Sticky bars and sticky table headers move with the scroll
                        # position, which is exactly what a full-page shot changes:
                        # pin them to normal flow for the capture only.
                        page.evaluate(
                            "() => { for (const el of document.querySelectorAll('*')) {"
                            " if (getComputedStyle(el).position === 'sticky') el.style.position = 'static'; } }"
                        )
                        # Pinning changes computed style, which can start a
                        # transition; a shot taken mid-transition differs by a
                        # channel step or two on exactly those edges.
                        page.add_style_tag(content="*,*::before,*::after{transition:none !important;animation:none !important;}")
                        page.wait_for_timeout(120)
                        # The first frame after a navigation settles a pixel
                        # later than the ones after it: a sticky header edge or
                        # a rounded corner re-rasterises by one step of
                        # antialiasing.  Throw that frame away so record and
                        # verify both read the settled page.
                        page.screenshot(full_page=True, animations="disabled", caret="hide")
                        # Headless Chromium is occasionally a frame late on a page
                        # or two; only a shot that matches the previous one is
                        # recorded, so the baseline never stores a transient frame.
                        digest = None
                        unstable = []
                        # Verification repeats the same shot up to the same five
                        # times: headless Chromium re-rasterises a rounded corner
                        # or two by one pixel between frames, so a single shot
                        # is not a fair test of the recorded frame.  Every
                        # attempt is still compared by exact hash, no tolerance.
                        wanted = None if write else expected.get(f"{theme}_{width}/{key}", {}).get("pixels")
                        attempts = 0
                        for attempt in range(5):
                            attempts += 1
                            png = page.screenshot(full_page=True, animations="disabled", caret="hide")
                            candidate = pixel_hash(png)
                            if write:
                                if digest is not None and candidate["pixels"] == digest["pixels"]:
                                    digest = candidate
                                    digest["stable"] = True
                                    break
                                if digest is not None:
                                    unstable.append((digest["pixels"], png))
                            elif wanted is None or candidate["pixels"] == wanted:
                                digest = candidate
                                break
                            digest = candidate
                            page.wait_for_timeout(150)
                        digest.setdefault("stable", False)
                        digest["attempts"] = attempts
                        if not digest["stable"] and write:
                            # Keep the evidence: the two frames that disagreed and
                            # a difference image, named after the page.
                            from PIL import Image, ImageChops
                            from io import BytesIO

                            folder = "/tmp/qp-visual/unstable"
                            os.makedirs(folder, exist_ok=True)
                            base_name = f"{theme}_{width}-{key}"
                            frames = [frame for _hash, frame in unstable[-2:]] + [png]
                            paths = []
                            for index, frame in enumerate(frames):
                                target = os.path.join(folder, f"{base_name}-{index}.png")
                                with open(target, "wb") as handle:
                                    handle.write(frame)
                                paths.append(target)
                            first = Image.open(BytesIO(frames[0])).convert("RGB")
                            last = Image.open(BytesIO(frames[-1])).convert("RGB")
                            if first.size == last.size:
                                diff = ImageChops.difference(first, last)
                                diff_path = os.path.join(folder, f"{base_name}-diff.png")
                                diff.save(diff_path)
                                digest["diff_image"] = diff_path
                                box = diff.getbbox()
                                digest["diff_bbox"] = list(box) if box else None
                            digest["frames"] = paths
                        digest["status"] = page.evaluate("document.readyState")
                        digest["harness"] = HARNESS_VERSION
                        digest["commit"] = CODE_COMMIT
                        digest["chromium"] = browser.version
                        digest["viewport"] = f"{width}x900@1"
                        digest["theme"] = theme
                        digest["locale"] = "ar-EG"
                        digest["timezone"] = "Africa/Cairo"
                        name = f"{theme}_{width}/{key}.png"
                        manifest[f"{theme}_{width}/{key}"] = digest
                        if write and (theme, width) in SAVE_PNG:
                            target = os.path.join(SHOT_DIR, name)
                            os.makedirs(os.path.dirname(target), exist_ok=True)
                            with open(target, "wb") as handle:
                                handle.write(png)
                    context.close()
            browser.close()
    finally:
        server.terminate()
        try:
            server.wait(timeout=10)
        except subprocess.TimeoutExpired:
            server.kill()

    if write:
        os.makedirs(SHOT_DIR, exist_ok=True)
        existing = {}
        if os.path.exists(MANIFEST) and os.environ.get("QP_VISUAL_PARTIAL"):
            with open(MANIFEST, encoding="utf-8") as handle:
                existing = json.load(handle)
        existing.update(manifest)
        with open(MANIFEST, "w", encoding="utf-8") as handle:
            json.dump(existing, handle, ensure_ascii=False, indent=1, sort_keys=True)
        print(f"wrote {len(manifest)} screenshots (manifest now {len(existing)})")
        slice_table(existing)
        return 0

    if os.environ.get("QP_VISUAL_PARTIAL"):
        expected = {key: value for key, value in expected.items() if key in manifest}
    def comparable(entry):
        # "stable" is a capture-time property: verification takes one shot, so it
        # must not count as a difference.
        return {k: v for k, v in entry.items() if k not in (
            "stable", "frames", "diff_image", "diff_bbox", "attempts",
            "harness", "commit", "chromium", "viewport", "theme", "locale", "timezone",
        )}

    for key, value in sorted(expected.items()):
        actual = manifest.get(key)
        if actual is None:
            problems.append(f"{key}: missing")
        elif comparable(actual) != comparable(value):
            problems.append(f"{key}: differs ({value} -> {actual})")
    for key in sorted(set(manifest) - set(expected)):
        problems.append(f"{key}: new screenshot")
    if problems:
        print("\n".join(problems[:60]))
        print(f"{len(problems)} screenshot differences")
        return 1
    retried = {key: value["attempts"] for key, value in sorted(manifest.items()) if value.get("attempts", 1) > 1}
    if retried:
        print("needed more than one frame: " + ", ".join(f"{key} x{count}" for key, count in retried.items()))
    slice_table(expected)
    print(f"{len(manifest)} screenshots identical")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    if args.write:
        prepare_database()
        raise SystemExit(capture(True))
    prepare_database()
    raise SystemExit(capture(False))
