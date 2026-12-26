BEGIN;
--
-- Create model SpecSheet
--
CREATE TABLE "dcp_specsheet" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "image" BLOB NOT NULL, "content_type" varchar(80) NOT NULL, "updated_at" datetime NOT NULL, "uploaded_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED);
CREATE INDEX "dcp_specsheet_uploaded_by_id_abcfe5a4" ON "dcp_specsheet" ("uploaded_by_id");
COMMIT;
