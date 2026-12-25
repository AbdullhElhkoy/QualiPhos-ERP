BEGIN;
--
-- Create model LocalLoading
--
CREATE TABLE "dcp_localloading" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "section" varchar(14) NOT NULL, "date" date NOT NULL, "customer_name" varchar(120) NOT NULL, "note" varchar(160) NOT NULL, "qc_specialist_name" varchar(120) NOT NULL, "qc_chemist_name" varchar(120) NOT NULL, "qc_chemist_role" varchar(20) NOT NULL, "created_at" datetime NOT NULL, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "customer_id" bigint NULL REFERENCES "dcp_customer" ("id") DEFERRABLE INITIALLY DEFERRED, "qc_chemist_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "report_id" bigint NULL REFERENCES "dcp_dcpreport" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model LocalLoadingRow
--
CREATE TABLE "dcp_localloadingrow" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "loading_type" varchar(10) NOT NULL, "gross_wt" decimal NOT NULL, "net_wt" decimal NOT NULL, "position" integer unsigned NOT NULL CHECK ("position" >= 0), "loading_id" bigint NOT NULL REFERENCES "dcp_localloading" ("id") DEFERRABLE INITIALLY DEFERRED);
CREATE INDEX "dcp_localloading_created_by_id_b81a9a11" ON "dcp_localloading" ("created_by_id");
CREATE INDEX "dcp_localloading_customer_id_9de27d7e" ON "dcp_localloading" ("customer_id");
CREATE INDEX "dcp_localloading_qc_chemist_id_b02aac74" ON "dcp_localloading" ("qc_chemist_id");
CREATE INDEX "dcp_localloading_report_id_94424a83" ON "dcp_localloading" ("report_id");
CREATE INDEX "dcp_localloadingrow_loading_id_005d2269" ON "dcp_localloadingrow" ("loading_id");
COMMIT;
