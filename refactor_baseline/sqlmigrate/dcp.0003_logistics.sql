BEGIN;
--
-- Create model Country
--
CREATE TABLE "dcp_country" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "name" varchar(80) NOT NULL UNIQUE, "is_active" bool NOT NULL, "created_at" datetime NOT NULL);
--
-- Create model Customer
--
CREATE TABLE "dcp_customer" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "name" varchar(120) NOT NULL UNIQUE, "code" varchar(40) NOT NULL, "is_active" bool NOT NULL, "created_at" datetime NOT NULL, "country_id" bigint NULL REFERENCES "dcp_country" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model Delivery
--
CREATE TABLE "dcp_delivery" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "delivered_at" datetime NOT NULL, "destination" varchar(12) NOT NULL, "broom_kg" decimal NOT NULL, "note" varchar(200) NOT NULL, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "customer_id" bigint NULL REFERENCES "dcp_customer" ("id") DEFERRABLE INITIALLY DEFERRED, "report_id" bigint NULL REFERENCES "dcp_dcpreport" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model Loading
--
CREATE TABLE "dcp_loading" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "loaded_at" datetime NOT NULL, "loading_type" varchar(10) NOT NULL, "container_no" varchar(40) NOT NULL, "classification" varchar(3) NOT NULL, "note" varchar(200) NOT NULL, "country_id" bigint NULL REFERENCES "dcp_country" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "customer_id" bigint NOT NULL REFERENCES "dcp_customer" ("id") DEFERRABLE INITIALLY DEFERRED, "report_id" bigint NULL REFERENCES "dcp_dcpreport" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model LoadingLine
--
CREATE TABLE "dcp_loadingline" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "bag_id" bigint NOT NULL UNIQUE REFERENCES "dcp_bag" ("id") DEFERRABLE INITIALLY DEFERRED, "loading_id" bigint NOT NULL REFERENCES "dcp_loading" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model Preparation
--
CREATE TABLE "dcp_preparation" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "packing_batch" varchar(40) NOT NULL, "sacks_count" integer unsigned NOT NULL CHECK ("sacks_count" >= 0), "prepared_at" datetime NOT NULL, "note" varchar(200) NOT NULL, "bag_id" bigint NOT NULL UNIQUE REFERENCES "dcp_bag" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "report_id" bigint NULL REFERENCES "dcp_dcpreport" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model SackGroup
--
CREATE TABLE "dcp_sackgroup" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "sacks_count" integer unsigned NOT NULL CHECK ("sacks_count" >= 0), "weight_per_sack_kg" decimal NOT NULL, "packing_batch" varchar(40) NOT NULL, "classification" varchar(3) NOT NULL, "opened_at" datetime NOT NULL, "note" varchar(200) NOT NULL, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "report_id" bigint NULL REFERENCES "dcp_dcpreport" ("id") DEFERRABLE INITIALLY DEFERRED, "source_bag_id" bigint NOT NULL REFERENCES "dcp_bag" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model DeliveryLine
--
CREATE TABLE "dcp_deliveryline" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "bag_id" bigint NULL REFERENCES "dcp_bag" ("id") DEFERRABLE INITIALLY DEFERRED, "delivery_id" bigint NOT NULL REFERENCES "dcp_delivery" ("id") DEFERRABLE INITIALLY DEFERRED, "sack_group_id" bigint NULL REFERENCES "dcp_sackgroup" ("id") DEFERRABLE INITIALLY DEFERRED);
CREATE INDEX "dcp_customer_country_id_014f0ba3" ON "dcp_customer" ("country_id");
CREATE INDEX "dcp_delivery_created_by_id_bc960a6f" ON "dcp_delivery" ("created_by_id");
CREATE INDEX "dcp_delivery_customer_id_b1aeb069" ON "dcp_delivery" ("customer_id");
CREATE INDEX "dcp_delivery_report_id_702de33c" ON "dcp_delivery" ("report_id");
CREATE INDEX "dcp_loading_country_id_708ae822" ON "dcp_loading" ("country_id");
CREATE INDEX "dcp_loading_created_by_id_035599b1" ON "dcp_loading" ("created_by_id");
CREATE INDEX "dcp_loading_customer_id_4dbd1a41" ON "dcp_loading" ("customer_id");
CREATE INDEX "dcp_loading_report_id_90f7f3f2" ON "dcp_loading" ("report_id");
CREATE INDEX "dcp_loadingline_loading_id_f6506af1" ON "dcp_loadingline" ("loading_id");
CREATE INDEX "dcp_preparation_created_by_id_390b3419" ON "dcp_preparation" ("created_by_id");
CREATE INDEX "dcp_preparation_report_id_662eb392" ON "dcp_preparation" ("report_id");
CREATE INDEX "dcp_sackgroup_created_by_id_bf083f61" ON "dcp_sackgroup" ("created_by_id");
CREATE INDEX "dcp_sackgroup_report_id_249b0d6c" ON "dcp_sackgroup" ("report_id");
CREATE INDEX "dcp_sackgroup_source_bag_id_de266b79" ON "dcp_sackgroup" ("source_bag_id");
CREATE INDEX "dcp_deliveryline_bag_id_54dde35c" ON "dcp_deliveryline" ("bag_id");
CREATE INDEX "dcp_deliveryline_delivery_id_c2a366df" ON "dcp_deliveryline" ("delivery_id");
CREATE INDEX "dcp_deliveryline_sack_group_id_8601c797" ON "dcp_deliveryline" ("sack_group_id");
COMMIT;
