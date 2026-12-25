BEGIN;
--
-- Alter field id on chatmessage
--
CREATE TABLE "new__dcp_chatmessage" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "text" text NOT NULL, "created_at" datetime NOT NULL, "author_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "room_id" integer NOT NULL REFERENCES "dcp_chatroom" ("id") DEFERRABLE INITIALLY DEFERRED);
INSERT INTO "new__dcp_chatmessage" ("text", "created_at", "author_id", "room_id", "id") SELECT "text", "created_at", "author_id", "room_id", "id" FROM "dcp_chatmessage";
DROP TABLE "dcp_chatmessage";
ALTER TABLE "new__dcp_chatmessage" RENAME TO "dcp_chatmessage";
CREATE INDEX "dcp_chatmessage_author_id_b61d74ce" ON "dcp_chatmessage" ("author_id");
CREATE INDEX "dcp_chatmessage_room_id_3cbe2e6f" ON "dcp_chatmessage" ("room_id");
--
-- Alter field id on chatread
--
CREATE TABLE "new__dcp_chatread" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "last_read_at" datetime NOT NULL, "room_id" integer NOT NULL REFERENCES "dcp_chatroom" ("id") DEFERRABLE INITIALLY DEFERRED, "user_id" bigint NOT NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED);
INSERT INTO "new__dcp_chatread" ("last_read_at", "room_id", "user_id", "id") SELECT "last_read_at", "room_id", "user_id", "id" FROM "dcp_chatread";
DROP TABLE "dcp_chatread";
ALTER TABLE "new__dcp_chatread" RENAME TO "dcp_chatread";
CREATE UNIQUE INDEX "dcp_chatread_room_id_user_id_3afe59e0_uniq" ON "dcp_chatread" ("room_id", "user_id");
CREATE INDEX "dcp_chatread_room_id_19efd237" ON "dcp_chatread" ("room_id");
CREATE INDEX "dcp_chatread_user_id_7f922976" ON "dcp_chatread" ("user_id");
--
-- Alter field id on chatroom
--
CREATE TABLE "new__dcp_chatroom" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "kind" varchar(10) NOT NULL, "shift_group" varchar(1) NOT NULL, "dm_key" varchar(20) NOT NULL, "created_at" datetime NOT NULL);
INSERT INTO "new__dcp_chatroom" ("kind", "shift_group", "dm_key", "created_at", "id") SELECT "kind", "shift_group", "dm_key", "created_at", "id" FROM "dcp_chatroom";
DROP TABLE "dcp_chatroom";
ALTER TABLE "new__dcp_chatroom" RENAME TO "dcp_chatroom";
CREATE INDEX "dcp_chatroom_dm_key_7db8129e" ON "dcp_chatroom" ("dm_key");
--
-- Alter field id on packingspec
--
CREATE TABLE "new__dcp_packingspec" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "batch_rule" text NOT NULL, "extra_rules" text NOT NULL, "updated_at" datetime NOT NULL, "updated_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED);
INSERT INTO "new__dcp_packingspec" ("batch_rule", "extra_rules", "updated_at", "updated_by_id", "id") SELECT "batch_rule", "extra_rules", "updated_at", "updated_by_id", "id" FROM "dcp_packingspec";
DROP TABLE "dcp_packingspec";
ALTER TABLE "new__dcp_packingspec" RENAME TO "dcp_packingspec";
CREATE INDEX "dcp_packingspec_updated_by_id_c966d4bd" ON "dcp_packingspec" ("updated_by_id");
--
-- Create model WarehouseReturn
--
CREATE TABLE "dcp_warehousereturn" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "returned_at" datetime NOT NULL, "kind" varchar(6) NOT NULL, "delivery_at" datetime NOT NULL, "ton_number" integer unsigned NOT NULL CHECK ("ton_number" >= 0), "c_number" varchar(8) NOT NULL, "batch" varchar(40) NOT NULL, "sacks_count" integer unsigned NOT NULL CHECK ("sacks_count" >= 0), "weight_per_sack_kg" decimal NOT NULL, "note" varchar(200) NOT NULL, "bag_id" bigint NULL REFERENCES "dcp_bag" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "report_id" bigint NULL REFERENCES "dcp_dcpreport" ("id") DEFERRABLE INITIALLY DEFERRED, "sack_group_id" bigint NULL REFERENCES "dcp_sackgroup" ("id") DEFERRABLE INITIALLY DEFERRED);
CREATE INDEX "dcp_warehousereturn_bag_id_b83b1a88" ON "dcp_warehousereturn" ("bag_id");
CREATE INDEX "dcp_warehousereturn_created_by_id_e05d9225" ON "dcp_warehousereturn" ("created_by_id");
CREATE INDEX "dcp_warehousereturn_report_id_e1e92413" ON "dcp_warehousereturn" ("report_id");
CREATE INDEX "dcp_warehousereturn_sack_group_id_cfdca5c6" ON "dcp_warehousereturn" ("sack_group_id");
COMMIT;
