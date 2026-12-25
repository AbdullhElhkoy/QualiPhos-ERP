BEGIN;
--
-- Change Meta options on packingbatch
--
-- (no-op)
--
-- Add field number to packingbatch
--
CREATE TABLE "new__dcp_packingbatch" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "number" varchar(20) NOT NULL, "name" varchar(40) NOT NULL UNIQUE, "is_active" bool NOT NULL, "created_at" datetime NOT NULL, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "kind" varchar(10) NOT NULL);
INSERT INTO "new__dcp_packingbatch" ("id", "name", "is_active", "created_at", "created_by_id", "kind", "number") SELECT "id", "name", "is_active", "created_at", "created_by_id", "kind", '' FROM "dcp_packingbatch";
DROP TABLE "dcp_packingbatch";
ALTER TABLE "new__dcp_packingbatch" RENAME TO "dcp_packingbatch";
CREATE INDEX "dcp_packingbatch_created_by_id_f45683da" ON "dcp_packingbatch" ("created_by_id");
--
-- Alter field name on packingbatch
--
CREATE TABLE "new__dcp_packingbatch" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "is_active" bool NOT NULL, "created_at" datetime NOT NULL, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "kind" varchar(10) NOT NULL, "number" varchar(20) NOT NULL, "name" varchar(40) NOT NULL);
INSERT INTO "new__dcp_packingbatch" ("id", "is_active", "created_at", "created_by_id", "kind", "number", "name") SELECT "id", "is_active", "created_at", "created_by_id", "kind", "number", "name" FROM "dcp_packingbatch";
DROP TABLE "dcp_packingbatch";
ALTER TABLE "new__dcp_packingbatch" RENAME TO "dcp_packingbatch";
CREATE INDEX "dcp_packingbatch_created_by_id_f45683da" ON "dcp_packingbatch" ("created_by_id");
--
-- Create constraint dcp_packingbatch_code_unique on model packingbatch
--
CREATE TABLE "new__dcp_packingbatch" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "name" varchar(40) NOT NULL, "is_active" bool NOT NULL, "created_at" datetime NOT NULL, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "kind" varchar(10) NOT NULL, "number" varchar(20) NOT NULL, CONSTRAINT "dcp_packingbatch_code_unique" UNIQUE ("name", "number"));
INSERT INTO "new__dcp_packingbatch" ("id", "name", "is_active", "created_at", "created_by_id", "kind", "number") SELECT "id", "name", "is_active", "created_at", "created_by_id", "kind", "number" FROM "dcp_packingbatch";
DROP TABLE "dcp_packingbatch";
ALTER TABLE "new__dcp_packingbatch" RENAME TO "dcp_packingbatch";
CREATE INDEX "dcp_packingbatch_created_by_id_f45683da" ON "dcp_packingbatch" ("created_by_id");
COMMIT;
