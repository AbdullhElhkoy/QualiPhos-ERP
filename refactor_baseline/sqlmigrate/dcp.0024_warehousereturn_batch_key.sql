BEGIN;
--
-- Add field batch_key to warehousereturn
--
CREATE TABLE "new__dcp_warehousereturn" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "batch_key" varchar(32) NOT NULL, "returned_at" datetime NOT NULL, "kind" varchar(6) NOT NULL, "delivery_at" datetime NOT NULL, "ton_number" integer unsigned NOT NULL CHECK ("ton_number" >= 0), "c_number" varchar(8) NOT NULL, "batch" varchar(40) NOT NULL, "sacks_count" integer unsigned NOT NULL CHECK ("sacks_count" >= 0), "weight_per_sack_kg" decimal NOT NULL, "note" varchar(200) NOT NULL, "bag_id" bigint NULL REFERENCES "dcp_bag" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "report_id" bigint NULL REFERENCES "dcp_dcpreport" ("id") DEFERRABLE INITIALLY DEFERRED, "sack_group_id" bigint NULL REFERENCES "dcp_sackgroup" ("id") DEFERRABLE INITIALLY DEFERRED);
INSERT INTO "new__dcp_warehousereturn" ("id", "returned_at", "kind", "delivery_at", "ton_number", "c_number", "batch", "sacks_count", "weight_per_sack_kg", "note", "bag_id", "created_by_id", "report_id", "sack_group_id", "batch_key") SELECT "id", "returned_at", "kind", "delivery_at", "ton_number", "c_number", "batch", "sacks_count", "weight_per_sack_kg", "note", "bag_id", "created_by_id", "report_id", "sack_group_id", '' FROM "dcp_warehousereturn";
DROP TABLE "dcp_warehousereturn";
ALTER TABLE "new__dcp_warehousereturn" RENAME TO "dcp_warehousereturn";
CREATE INDEX "dcp_warehousereturn_bag_id_b83b1a88" ON "dcp_warehousereturn" ("bag_id");
CREATE INDEX "dcp_warehousereturn_created_by_id_e05d9225" ON "dcp_warehousereturn" ("created_by_id");
CREATE INDEX "dcp_warehousereturn_report_id_e1e92413" ON "dcp_warehousereturn" ("report_id");
CREATE INDEX "dcp_warehousereturn_sack_group_id_cfdca5c6" ON "dcp_warehousereturn" ("sack_group_id");
COMMIT;
