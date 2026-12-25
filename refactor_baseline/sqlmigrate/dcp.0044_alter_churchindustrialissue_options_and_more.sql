BEGIN;
--
-- Create model ChurchAcidIssue
--
CREATE TABLE "dcp_churchacidissue" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "date" date NOT NULL, "shift_no" smallint unsigned NOT NULL CHECK ("shift_no" >= 0), "shift_group" varchar(10) NOT NULL, "source" varchar(14) NOT NULL, "quantity" integer unsigned NOT NULL CHECK ("quantity" >= 0), "note" varchar(160) NOT NULL, "created_at" datetime NOT NULL, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "report_id" bigint NULL REFERENCES "dcp_dcpreport" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Raw Python operation
--
-- THIS OPERATION CANNOT BE WRITTEN AS SQL
--
-- Change Meta options on churchindustrialissue
--
-- (no-op)
--
-- Remove field destination from churchindustrialissue
--
ALTER TABLE "dcp_churchindustrialissue" DROP COLUMN "destination";
CREATE INDEX "dcp_churchacidissue_created_by_id_0aa25d8c" ON "dcp_churchacidissue" ("created_by_id");
CREATE INDEX "dcp_churchacidissue_report_id_00de8e16" ON "dcp_churchacidissue" ("report_id");
COMMIT;
