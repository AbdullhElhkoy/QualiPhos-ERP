BEGIN;
--
-- Create model ChurchIndustrialConversion
--
CREATE TABLE "dcp_churchindustrialconversion" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "date" date NOT NULL, "shift_no" smallint unsigned NOT NULL CHECK ("shift_no" >= 0), "shift_group" varchar(10) NOT NULL, "broom_quantity" integer unsigned NOT NULL CHECK ("broom_quantity" >= 0), "industrial_quantity" integer unsigned NOT NULL CHECK ("industrial_quantity" >= 0), "note" varchar(160) NOT NULL, "created_at" datetime NOT NULL, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "report_id" bigint NULL REFERENCES "dcp_dcpreport" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model ChurchIndustrialIssue
--
CREATE TABLE "dcp_churchindustrialissue" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "date" date NOT NULL, "shift_no" smallint unsigned NOT NULL CHECK ("shift_no" >= 0), "shift_group" varchar(10) NOT NULL, "destination" varchar(10) NOT NULL, "quantity" integer unsigned NOT NULL CHECK ("quantity" >= 0), "note" varchar(160) NOT NULL, "created_at" datetime NOT NULL, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "report_id" bigint NULL REFERENCES "dcp_dcpreport" ("id") DEFERRABLE INITIALLY DEFERRED);
CREATE INDEX "dcp_churchindustrialconversion_created_by_id_264f1bc2" ON "dcp_churchindustrialconversion" ("created_by_id");
CREATE INDEX "dcp_churchindustrialconversion_report_id_23d65c13" ON "dcp_churchindustrialconversion" ("report_id");
CREATE INDEX "dcp_churchindustrialissue_created_by_id_7c2d2815" ON "dcp_churchindustrialissue" ("created_by_id");
CREATE INDEX "dcp_churchindustrialissue_report_id_5c28cf32" ON "dcp_churchindustrialissue" ("report_id");
COMMIT;
