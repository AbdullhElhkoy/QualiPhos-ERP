BEGIN;
--
-- Alter field customer on loading
--
CREATE TABLE "new__dcp_loading" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "customer_id" bigint NULL REFERENCES "dcp_customer" ("id") DEFERRABLE INITIALLY DEFERRED, "loaded_at" datetime NOT NULL, "loading_type" varchar(10) NOT NULL, "container_no" varchar(40) NOT NULL, "classification" varchar(3) NOT NULL, "note" varchar(200) NOT NULL, "country_id" bigint NULL REFERENCES "dcp_country" ("id") DEFERRABLE INITIALLY DEFERRED, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "report_id" bigint NULL REFERENCES "dcp_dcpreport" ("id") DEFERRABLE INITIALLY DEFERRED);
INSERT INTO "new__dcp_loading" ("id", "loaded_at", "loading_type", "container_no", "classification", "note", "country_id", "created_by_id", "report_id", "customer_id") SELECT "id", "loaded_at", "loading_type", "container_no", "classification", "note", "country_id", "created_by_id", "report_id", "customer_id" FROM "dcp_loading";
DROP TABLE "dcp_loading";
ALTER TABLE "new__dcp_loading" RENAME TO "dcp_loading";
CREATE INDEX "dcp_loading_customer_id_4dbd1a41" ON "dcp_loading" ("customer_id");
CREATE INDEX "dcp_loading_country_id_708ae822" ON "dcp_loading" ("country_id");
CREATE INDEX "dcp_loading_created_by_id_035599b1" ON "dcp_loading" ("created_by_id");
CREATE INDEX "dcp_loading_report_id_90f7f3f2" ON "dcp_loading" ("report_id");
COMMIT;
