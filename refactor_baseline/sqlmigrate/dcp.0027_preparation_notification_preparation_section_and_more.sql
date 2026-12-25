BEGIN;
--
-- Add field notification to preparation
--
ALTER TABLE "dcp_preparation" ADD COLUMN "notification_id" bigint NULL REFERENCES "dcp_salesnotification" ("id") DEFERRABLE INITIALLY DEFERRED;
--
-- Add field section to preparation
--
CREATE TABLE "new__dcp_preparation" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "packing_batch" varchar(40) NOT NULL, "sacks_count" integer unsigned NOT NULL CHECK ("sacks_count" >= 0), "prepared_at" datetime NOT NULL, "note" varchar(200) NOT NULL, "bag_id" bigint NOT NULL UNIQUE REFERENCES "dcp_bag" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "report_id" bigint NULL REFERENCES "dcp_dcpreport" ("id") DEFERRABLE INITIALLY DEFERRED, "notification_id" bigint NULL REFERENCES "dcp_salesnotification" ("id") DEFERRABLE INITIALLY DEFERRED, "section" varchar(14) NOT NULL);
INSERT INTO "new__dcp_preparation" ("id", "packing_batch", "sacks_count", "prepared_at", "note", "bag_id", "created_by_id", "report_id", "notification_id", "section") SELECT "id", "packing_batch", "sacks_count", "prepared_at", "note", "bag_id", "created_by_id", "report_id", "notification_id", '' FROM "dcp_preparation";
DROP TABLE "dcp_preparation";
ALTER TABLE "new__dcp_preparation" RENAME TO "dcp_preparation";
CREATE INDEX "dcp_preparation_created_by_id_390b3419" ON "dcp_preparation" ("created_by_id");
CREATE INDEX "dcp_preparation_report_id_662eb392" ON "dcp_preparation" ("report_id");
CREATE INDEX "dcp_preparation_notification_id_39de9258" ON "dcp_preparation" ("notification_id");
--
-- Create model SalesInstalment
--
CREATE TABLE "dcp_salesinstalment" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "pi" varchar(40) NOT NULL, "batch_no" varchar(40) NOT NULL, "quantity" decimal NOT NULL, "bags" varchar(60) NOT NULL, "sacks" varchar(60) NOT NULL, "pallets" varchar(20) NOT NULL, "container_cap" varchar(30) NOT NULL, "pro_date" varchar(20) NOT NULL, "exp_date" varchar(20) NOT NULL, "note" varchar(160) NOT NULL, "position" smallint unsigned NOT NULL CHECK ("position" >= 0), "notification_id" bigint NOT NULL REFERENCES "dcp_salesnotification" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Add field instalment to preparation
--
ALTER TABLE "dcp_preparation" ADD COLUMN "instalment_id" bigint NULL REFERENCES "dcp_salesinstalment" ("id") DEFERRABLE INITIALLY DEFERRED;
--
-- Raw Python operation
--
-- THIS OPERATION CANNOT BE WRITTEN AS SQL
CREATE INDEX "dcp_salesinstalment_notification_id_d6e8b991" ON "dcp_salesinstalment" ("notification_id");
CREATE INDEX "dcp_preparation_instalment_id_a81f0d3b" ON "dcp_preparation" ("instalment_id");
COMMIT;
