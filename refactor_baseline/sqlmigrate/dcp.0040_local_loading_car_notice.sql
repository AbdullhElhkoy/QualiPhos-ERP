BEGIN;
--
-- Add field car_number to localloading
--
CREATE TABLE "new__dcp_localloading" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "car_number" varchar(40) NOT NULL, "section" varchar(14) NOT NULL, "date" date NOT NULL, "customer_name" varchar(120) NOT NULL, "note" varchar(160) NOT NULL, "qc_specialist_name" varchar(120) NOT NULL, "qc_chemist_name" varchar(120) NOT NULL, "qc_chemist_role" varchar(20) NOT NULL, "created_at" datetime NOT NULL, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "customer_id" bigint NULL REFERENCES "dcp_customer" ("id") DEFERRABLE INITIALLY DEFERRED, "qc_chemist_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "report_id" bigint NULL REFERENCES "dcp_dcpreport" ("id") DEFERRABLE INITIALLY DEFERRED);
INSERT INTO "new__dcp_localloading" ("id", "section", "date", "customer_name", "note", "qc_specialist_name", "qc_chemist_name", "qc_chemist_role", "created_at", "created_by_id", "customer_id", "qc_chemist_id", "report_id", "car_number") SELECT "id", "section", "date", "customer_name", "note", "qc_specialist_name", "qc_chemist_name", "qc_chemist_role", "created_at", "created_by_id", "customer_id", "qc_chemist_id", "report_id", '' FROM "dcp_localloading";
DROP TABLE "dcp_localloading";
ALTER TABLE "new__dcp_localloading" RENAME TO "dcp_localloading";
CREATE INDEX "dcp_localloading_created_by_id_b81a9a11" ON "dcp_localloading" ("created_by_id");
CREATE INDEX "dcp_localloading_customer_id_9de27d7e" ON "dcp_localloading" ("customer_id");
CREATE INDEX "dcp_localloading_qc_chemist_id_b02aac74" ON "dcp_localloading" ("qc_chemist_id");
CREATE INDEX "dcp_localloading_report_id_94424a83" ON "dcp_localloading" ("report_id");
--
-- Add field notification to localloading
--
ALTER TABLE "dcp_localloading" ADD COLUMN "notification_id" bigint NULL REFERENCES "dcp_salesnotification" ("id") DEFERRABLE INITIALLY DEFERRED;
CREATE INDEX "dcp_localloading_notification_id_512736e3" ON "dcp_localloading" ("notification_id");
COMMIT;
