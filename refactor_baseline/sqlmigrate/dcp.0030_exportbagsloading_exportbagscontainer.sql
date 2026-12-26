BEGIN;
--
-- Create model ExportBagsLoading
--
CREATE TABLE "dcp_exportbagsloading" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "date" date NOT NULL, "qc_specialist_name" varchar(120) NOT NULL, "qc_chemist_name" varchar(120) NOT NULL, "qc_chemist_role" varchar(20) NOT NULL, "created_at" datetime NOT NULL, "instalment_id" bigint NOT NULL REFERENCES "dcp_salesinstalment" ("id") DEFERRABLE INITIALLY DEFERRED, "notification_id" bigint NOT NULL REFERENCES "dcp_salesnotification" ("id") DEFERRABLE INITIALLY DEFERRED, "qc_chemist_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "qc_specialist_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "report_id" bigint NULL REFERENCES "dcp_dcpreport" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model ExportBagsContainer
--
CREATE TABLE "dcp_exportbagscontainer" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "container_no" varchar(40) NOT NULL, "gross_wt" decimal NOT NULL, "net_wt" decimal NOT NULL, "position" integer unsigned NOT NULL CHECK ("position" >= 0), "loading_id" bigint NOT NULL REFERENCES "dcp_exportbagsloading" ("id") DEFERRABLE INITIALLY DEFERRED);
CREATE INDEX "dcp_exportbagsloading_instalment_id_3d01fea4" ON "dcp_exportbagsloading" ("instalment_id");
CREATE INDEX "dcp_exportbagsloading_notification_id_5e4080f2" ON "dcp_exportbagsloading" ("notification_id");
CREATE INDEX "dcp_exportbagsloading_qc_chemist_id_45c97f4f" ON "dcp_exportbagsloading" ("qc_chemist_id");
CREATE INDEX "dcp_exportbagsloading_qc_specialist_id_28b7133f" ON "dcp_exportbagsloading" ("qc_specialist_id");
CREATE INDEX "dcp_exportbagsloading_report_id_7a2a3729" ON "dcp_exportbagsloading" ("report_id");
CREATE INDEX "dcp_exportbagscontainer_loading_id_8d8e7a15" ON "dcp_exportbagscontainer" ("loading_id");
COMMIT;
