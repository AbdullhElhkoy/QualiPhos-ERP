BEGIN;
--
-- Create model PackingBatch
--
CREATE TABLE "dcp_packingbatch" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "name" varchar(40) NOT NULL UNIQUE, "is_active" bool NOT NULL, "created_at" datetime NOT NULL, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED);
CREATE INDEX "dcp_packingbatch_created_by_id_f45683da" ON "dcp_packingbatch" ("created_by_id");
COMMIT;
