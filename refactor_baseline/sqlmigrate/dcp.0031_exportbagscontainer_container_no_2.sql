BEGIN;
--
-- Add field container_no_2 to exportbagscontainer
--
CREATE TABLE "new__dcp_exportbagscontainer" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "container_no_2" varchar(40) NOT NULL, "container_no" varchar(40) NOT NULL, "gross_wt" decimal NOT NULL, "net_wt" decimal NOT NULL, "position" integer unsigned NOT NULL CHECK ("position" >= 0), "loading_id" bigint NOT NULL REFERENCES "dcp_exportbagsloading" ("id") DEFERRABLE INITIALLY DEFERRED);
INSERT INTO "new__dcp_exportbagscontainer" ("id", "container_no", "gross_wt", "net_wt", "position", "loading_id", "container_no_2") SELECT "id", "container_no", "gross_wt", "net_wt", "position", "loading_id", '' FROM "dcp_exportbagscontainer";
DROP TABLE "dcp_exportbagscontainer";
ALTER TABLE "new__dcp_exportbagscontainer" RENAME TO "dcp_exportbagscontainer";
CREATE INDEX "dcp_exportbagscontainer_loading_id_8d8e7a15" ON "dcp_exportbagscontainer" ("loading_id");
COMMIT;
