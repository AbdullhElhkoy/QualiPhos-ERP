BEGIN;
--
-- Create model PackingBoxNumbers
--
CREATE TABLE "dcp_packingboxnumbers" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "kind" varchar(10) NOT NULL UNIQUE, "number_1" varchar(20) NOT NULL, "number_2" varchar(20) NOT NULL, "updated_at" datetime NOT NULL);
COMMIT;
