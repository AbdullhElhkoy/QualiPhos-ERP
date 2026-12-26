"""بناء ملف .mo من كتالوج موجود من غير أداة msgfmt.

البيئة هنا مفيهاش gettext، وDjango محتاج .mo. السكربت بيقرا الكتالوج الحالي
بـgettext، بيضيف/بيحدّث مفاتيح من ملف JSON، وبيكتب .mo بنفس الصيغة القياسية.
المفاتيح القديمة بتفضل زي ما هي بالحرف.
"""

import gettext
import json
import struct
import sys
from pathlib import Path


def load(path):
    with open(path, "rb") as handle:
        return dict(gettext.GNUTranslations(handle)._catalog)


def write(catalog, path):
    items = sorted(catalog.items())
    originals, translated = [], []
    for msgid, msgstr in items:
        originals.append(msgid.encode("utf-8"))
        translated.append(msgstr.encode("utf-8"))

    count = len(items)
    header_size = 7 * 4
    orig_table = header_size
    trans_table = orig_table + count * 8
    strings_start = trans_table + count * 8

    orig_blob = b""
    orig_offsets = []
    for text in originals:
        orig_offsets.append((len(text), strings_start + len(orig_blob)))
        orig_blob += text + b"\x00"

    trans_start = strings_start + len(orig_blob)
    trans_blob = b""
    trans_offsets = []
    for text in translated:
        trans_offsets.append((len(text), trans_start + len(trans_blob)))
        trans_blob += text + b"\x00"

    out = struct.pack("<7I", 0x950412DE, 0, count, orig_table, trans_table, 0, 0)
    for length, offset in orig_offsets:
        out += struct.pack("<2I", length, offset)
    for length, offset in trans_offsets:
        out += struct.pack("<2I", length, offset)
    out += orig_blob + trans_blob
    Path(path).write_bytes(out)


def main():
    mo_path = Path(sys.argv[1])
    additions = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
    before = load(mo_path)
    after = dict(before)
    after.update(additions)
    write(after, mo_path)
    changed = [key for key in before if before[key] != after.get(key)]
    print(f"entries: {len(before)} -> {len(after)}, added {len(after) - len(before)}, "
          f"changed {len(changed)}")
    if changed:
        raise SystemExit(f"مفاتيح قديمة اتغيرت: {changed}")


if __name__ == "__main__":
    main()
