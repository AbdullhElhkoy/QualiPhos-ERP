BEGIN;
--
-- Create model ChurchBagProduction
--
CREATE TABLE "dcp_churchbagproduction" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "date" date NOT NULL, "shift_no" smallint unsigned NOT NULL CHECK ("shift_no" >= 0), "shift_group" varchar(10) NOT NULL, "quantity" integer unsigned NOT NULL CHECK ("quantity" >= 0), "note" varchar(160) NOT NULL, "created_at" datetime NOT NULL, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "report_id" bigint NULL REFERENCES "dcp_dcpreport" ("id") DEFERRABLE INITIALLY DEFERRED);
CREATE INDEX "dcp_churchbagproduction_created_by_id_58c74dc5" ON "dcp_churchbagproduction" ("created_by_id");
CREATE INDEX "dcp_churchbagproduction_report_id_26364c9a" ON "dcp_churchbagproduction" ("report_id");
COMMIT;
