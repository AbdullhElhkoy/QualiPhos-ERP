BEGIN;
--
-- Add field section to exportbagsloading
--
CREATE TABLE "new__dcp_exportbagsloading" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "section" varchar(14) NOT NULL, "date" date NOT NULL, "qc_specialist_name" varchar(120) NOT NULL, "qc_chemist_name" varchar(120) NOT NULL, "qc_chemist_role" varchar(20) NOT NULL, "created_at" datetime NOT NULL, "instalment_id" bigint NOT NULL REFERENCES "dcp_salesinstalment" ("id") DEFERRABLE INITIALLY DEFERRED, "notification_id" bigint NOT NULL REFERENCES "dcp_salesnotification" ("id") DEFERRABLE INITIALLY DEFERRED, "qc_chemist_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "qc_specialist_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "report_id" bigint NULL REFERENCES "dcp_dcpreport" ("id") DEFERRABLE INITIALLY DEFERRED);
INSERT INTO "new__dcp_exportbagsloading" ("id", "date", "qc_specialist_name", "qc_chemist_name", "qc_chemist_role", "created_at", "instalment_id", "notification_id", "qc_chemist_id", "qc_specialist_id", "report_id", "section") SELECT "id", "date", "qc_specialist_name", "qc_chemist_name", "qc_chemist_role", "created_at", "instalment_id", "notification_id", "qc_chemist_id", "qc_specialist_id", "report_id", 'bags_export' FROM "dcp_exportbagsloading";
DROP TABLE "dcp_exportbagsloading";
ALTER TABLE "new__dcp_exportbagsloading" RENAME TO "dcp_exportbagsloading";
CREATE INDEX "dcp_exportbagsloading_instalment_id_3d01fea4" ON "dcp_exportbagsloading" ("instalment_id");
CREATE INDEX "dcp_exportbagsloading_notification_id_5e4080f2" ON "dcp_exportbagsloading" ("notification_id");
CREATE INDEX "dcp_exportbagsloading_qc_chemist_id_45c97f4f" ON "dcp_exportbagsloading" ("qc_chemist_id");
CREATE INDEX "dcp_exportbagsloading_qc_specialist_id_28b7133f" ON "dcp_exportbagsloading" ("qc_specialist_id");
CREATE INDEX "dcp_exportbagsloading_report_id_7a2a3729" ON "dcp_exportbagsloading" ("report_id");
COMMIT;
