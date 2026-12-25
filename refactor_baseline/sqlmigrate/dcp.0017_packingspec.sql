BEGIN;
--
-- Create model PackingSpec
--
CREATE TABLE "dcp_packingspec" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "batch_rule" text NOT NULL, "extra_rules" text NOT NULL, "updated_at" datetime NOT NULL, "updated_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED);
CREATE INDEX "dcp_packingspec_updated_by_id_c966d4bd" ON "dcp_packingspec" ("updated_by_id");
COMMIT;
