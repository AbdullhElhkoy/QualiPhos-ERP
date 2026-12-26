BEGIN;
--
-- Create model SalesNotice
--
CREATE TABLE "dcp_salesnotice" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "kind" varchar(10) NOT NULL, "title" varchar(160) NOT NULL, "customer" varchar(120) NOT NULL, "item_summary" varchar(160) NOT NULL, "change_summary" varchar(400) NOT NULL, "created_at" datetime NOT NULL, "actor_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model SalesNotification
--
CREATE TABLE "dcp_salesnotification" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "kind" varchar(10) NOT NULL, "number" integer unsigned NOT NULL CHECK ("number" >= 0), "date" date NOT NULL, "sector" varchar(30) NOT NULL, "country" varchar(60) NOT NULL, "pi" varchar(40) NOT NULL, "purchase_request" varchar(60) NOT NULL, "customer_name" varchar(120) NOT NULL, "customer_code" varchar(30) NOT NULL, "sales_order" varchar(40) NOT NULL, "packing_code" varchar(30) NOT NULL, "packing_desc" varchar(160) NOT NULL, "sticker" bool NOT NULL, "sticker_url" varchar(300) NOT NULL, "pallets" varchar(20) NOT NULL, "container_cap" varchar(30) NOT NULL, "sacks" varchar(60) NOT NULL, "bags" varchar(60) NOT NULL, "notes" varchar(200) NOT NULL, "batch_no" varchar(40) NOT NULL, "pro_date" varchar(20) NOT NULL, "exp_date" varchar(20) NOT NULL, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model SalesNotificationItem
--
CREATE TABLE "dcp_salesnotificationitem" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "code" varchar(30) NOT NULL, "name" varchar(120) NOT NULL, "quantity" decimal NOT NULL, "unit" varchar(10) NOT NULL, "note" varchar(160) NOT NULL, "position" smallint unsigned NOT NULL CHECK ("position" >= 0), "notification_id" bigint NOT NULL REFERENCES "dcp_salesnotification" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model SalesNoticeSeen
--
CREATE TABLE "dcp_salesnoticeseen" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "seen_at" datetime NOT NULL, "notice_id" bigint NOT NULL REFERENCES "dcp_salesnotice" ("id") DEFERRABLE INITIALLY DEFERRED, "user_id" bigint NOT NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create constraint dcp_sales_kind_number on model salesnotification
--
CREATE TABLE "new__dcp_salesnotification" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "kind" varchar(10) NOT NULL, "number" integer unsigned NOT NULL CHECK ("number" >= 0), "date" date NOT NULL, "sector" varchar(30) NOT NULL, "country" varchar(60) NOT NULL, "pi" varchar(40) NOT NULL, "purchase_request" varchar(60) NOT NULL, "customer_name" varchar(120) NOT NULL, "customer_code" varchar(30) NOT NULL, "sales_order" varchar(40) NOT NULL, "packing_code" varchar(30) NOT NULL, "packing_desc" varchar(160) NOT NULL, "sticker" bool NOT NULL, "sticker_url" varchar(300) NOT NULL, "pallets" varchar(20) NOT NULL, "container_cap" varchar(30) NOT NULL, "sacks" varchar(60) NOT NULL, "bags" varchar(60) NOT NULL, "notes" varchar(200) NOT NULL, "batch_no" varchar(40) NOT NULL, "pro_date" varchar(20) NOT NULL, "exp_date" varchar(20) NOT NULL, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, CONSTRAINT "dcp_sales_kind_number" UNIQUE ("kind", "number"));
INSERT INTO "new__dcp_salesnotification" ("id", "kind", "number", "date", "sector", "country", "pi", "purchase_request", "customer_name", "customer_code", "sales_order", "packing_code", "packing_desc", "sticker", "sticker_url", "pallets", "container_cap", "sacks", "bags", "notes", "batch_no", "pro_date", "exp_date", "created_at", "updated_at", "created_by_id") SELECT "id", "kind", "number", "date", "sector", "country", "pi", "purchase_request", "customer_name", "customer_code", "sales_order", "packing_code", "packing_desc", "sticker", "sticker_url", "pallets", "container_cap", "sacks", "bags", "notes", "batch_no", "pro_date", "exp_date", "created_at", "updated_at", "created_by_id" FROM "dcp_salesnotification";
DROP TABLE "dcp_salesnotification";
ALTER TABLE "new__dcp_salesnotification" RENAME TO "dcp_salesnotification";
CREATE INDEX "dcp_salesnotice_actor_id_6b94a2d3" ON "dcp_salesnotice" ("actor_id");
CREATE INDEX "dcp_salesnotificationitem_notification_id_84fe01a8" ON "dcp_salesnotificationitem" ("notification_id");
CREATE INDEX "dcp_salesnoticeseen_notice_id_5f25dc39" ON "dcp_salesnoticeseen" ("notice_id");
CREATE INDEX "dcp_salesnoticeseen_user_id_8e219096" ON "dcp_salesnoticeseen" ("user_id");
CREATE INDEX "dcp_salesnotification_created_by_id_92cce51c" ON "dcp_salesnotification" ("created_by_id");
--
-- Create constraint dcp_sales_notice_one_per_user on model salesnoticeseen
--
CREATE TABLE "new__dcp_salesnoticeseen" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "seen_at" datetime NOT NULL, "notice_id" bigint NOT NULL REFERENCES "dcp_salesnotice" ("id") DEFERRABLE INITIALLY DEFERRED, "user_id" bigint NOT NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, CONSTRAINT "dcp_sales_notice_one_per_user" UNIQUE ("notice_id", "user_id"));
INSERT INTO "new__dcp_salesnoticeseen" ("id", "seen_at", "notice_id", "user_id") SELECT "id", "seen_at", "notice_id", "user_id" FROM "dcp_salesnoticeseen";
DROP TABLE "dcp_salesnoticeseen";
ALTER TABLE "new__dcp_salesnoticeseen" RENAME TO "dcp_salesnoticeseen";
CREATE INDEX "dcp_salesnoticeseen_notice_id_5f25dc39" ON "dcp_salesnoticeseen" ("notice_id");
CREATE INDEX "dcp_salesnoticeseen_user_id_8e219096" ON "dcp_salesnoticeseen" ("user_id");
COMMIT;
