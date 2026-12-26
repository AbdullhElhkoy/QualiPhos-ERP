BEGIN;
--
-- Alter field loading_type on localloadingrow
--
CREATE TABLE "new__dcp_localloadingrow" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "loading_type" varchar(10) NOT NULL, "gross_wt" decimal NOT NULL, "net_wt" decimal NOT NULL, "position" integer unsigned NOT NULL CHECK ("position" >= 0), "loading_id" bigint NOT NULL REFERENCES "dcp_localloading" ("id") DEFERRABLE INITIALLY DEFERRED);
INSERT INTO "new__dcp_localloadingrow" ("id", "gross_wt", "net_wt", "position", "loading_id", "loading_type") SELECT "id", "gross_wt", "net_wt", "position", "loading_id", "loading_type" FROM "dcp_localloadingrow";
DROP TABLE "dcp_localloadingrow";
ALTER TABLE "new__dcp_localloadingrow" RENAME TO "dcp_localloadingrow";
CREATE INDEX "dcp_localloadingrow_loading_id_005d2269" ON "dcp_localloadingrow" ("loading_id");
COMMIT;
