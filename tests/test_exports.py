"""Excel and PDF exports: compare what is inside the file, not the bytes.

Excel is compared cell by cell (value, number format, font, fill, alignment,
borders), plus sheet names, merged ranges, row heights, column widths and the
frozen pane.  PDFs are compared as extracted text and as the hash of every page
rendered at 100 dpi.
"""

import hashlib

from django.test import TestCase

from tests.fixtures_data import build_fixtures
from tests.support import (
    client_for,
    normalize_text,
    frozen_time,
    pdf_page_hashes,
    pdf_text,
    seed_random,
    store_or_compare,
    workbook_digest,
)

EXPORTS = [
    ("records_production_xlsx", "/records/production/export.xlsx", "xlsx"),
    ("records_production_pdf", "/records/production/export.pdf", "pdf"),
    ("records_sacks_xlsx", "/records/sacks/export.xlsx", "xlsx"),
    ("records_sacks_pdf", "/records/sacks/export.pdf", "pdf"),
    ("records_delivery_xlsx", "/records/delivery/export.xlsx", "xlsx"),
    ("records_delivery_pdf", "/records/delivery/export.pdf", "pdf"),
    ("records_return_store_xlsx", "/records/return-store/export.xlsx", "xlsx"),
    ("records_return_store_pdf", "/records/return-store/export.pdf", "pdf"),
    ("records_return_customers_xlsx", "/records/return-customers/export.xlsx", "xlsx"),
    ("records_return_customers_pdf", "/records/return-customers/export.pdf", "pdf"),
    ("records_preparation_xlsx", "/records/preparation/export.xlsx", "xlsx"),
    ("records_preparation_pdf", "/records/preparation/export.pdf", "pdf"),
    ("records_loading_xlsx", "/records/loading/export.xlsx", "xlsx"),
    ("records_loading_pdf", "/records/loading/export.pdf", "pdf"),
    ("all_bags_xlsx", "/entry/bags/export/", "xlsx"),
    ("all_bags_pdf", "/entry/bags/export.pdf", "pdf"),
    ("classify_xlsx", "/entry/production/classify.xlsx", "xlsx"),
    ("classify_pdf", "/entry/production/classify.pdf", "pdf"),
    ("packing_shift_xlsx", "/packing/shift/export.xlsx", "xlsx"),
    ("packing_shift_pdf", "/packing/shift/export.pdf", "pdf"),
    ("packing_sacks_xlsx", "/packing/sacks-data/export.xlsx", "xlsx"),
    ("packing_sacks_pdf", "/packing/sacks-data/export.pdf", "pdf"),
    ("packing_batches_xlsx", "/packing/batches/export/", "xlsx"),
    ("listing_xlsx", "/listing/export.xlsx", "xlsx"),
]

# The PDF of the loading record section is broken in the original code; the
# golden keeps the 500 so a change in that behaviour is noticed.
KNOWN_BROKEN = {"/records/loading/export.pdf"}


class ExportTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        with frozen_time():
            seed_random()
            cls.fx = build_fixtures()

    def test_exports(self):
        client = client_for(self.fx["users"]["admin"], language="ar")
        for key, path, kind in EXPORTS:
            with frozen_time():
                response = client.get(path)
                if response.status_code != 200:
                    store_or_compare(f"exports/{key}", {
                        "status": response.status_code,
                        "path": path,
                        "kind": kind,
                    })
                    continue
                blob = response.content
                content_type = response.headers.get("Content-Type", "").split(";")[0]
                if content_type != "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" \
                        and content_type != "application/pdf":
                    store_or_compare(f"exports/{key}", {
                        "status": response.status_code,
                        "path": path,
                        "kind": kind,
                        "content_type": content_type,
                        "disposition": response.headers.get("Content-Disposition", ""),
                        "body_sha256": hashlib.sha256(
                            normalize_text(blob.decode("utf-8", "replace")).encode("utf-8")
                        ).hexdigest(),
                        "body_head": normalize_text(blob[:400].decode("utf-8", "replace")),
                    })
                    continue
                if kind == "xlsx":
                    digest = {
                        "status": 200,
                        "path": path,
                        "kind": kind,
                        "content_type": response.headers.get("Content-Type", "").split(";")[0],
                        "disposition": response.headers.get("Content-Disposition", ""),
                        "workbook": workbook_digest(blob),
                    }
                else:
                    digest = {
                        "status": 200,
                        "path": path,
                        "kind": kind,
                        "content_type": response.headers.get("Content-Type", "").split(";")[0],
                        "disposition": response.headers.get("Content-Disposition", ""),
                        "text": pdf_text(blob),
                        "pages": pdf_page_hashes(blob),
                    }
            store_or_compare(f"exports/{key}", digest)
