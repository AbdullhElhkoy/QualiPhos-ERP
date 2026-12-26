BEGIN;
--
-- Add field kind to packingbatch
--
CREATE TABLE "new__dcp_packingbatch" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "kind" varchar(10) NOT NULL, "name" varchar(40) NOT NULL UNIQUE, "is_active" bool NOT NULL, "created_at" datetime NOT NULL, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED);
INSERT INTO "new__dcp_packingbatch" ("id", "name", "is_active", "created_at", "created_by_id", "kind") SELECT "id", "name", "is_active", "created_at", "created_by_id", '' FROM "dcp_packingbatch";
DROP TABLE "dcp_packingbatch";
ALTER TABLE "new__dcp_packingbatch" RENAME TO "dcp_packingbatch";
CREATE INDEX "dcp_packingbatch_created_by_id_f45683da" ON "dcp_packingbatch" ("created_by_id");
COMMIT;
