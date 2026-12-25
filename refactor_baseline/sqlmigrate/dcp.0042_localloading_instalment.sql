BEGIN;
--
-- Add field instalment to localloading
--
ALTER TABLE "dcp_localloading" ADD COLUMN "instalment_id" bigint NULL REFERENCES "dcp_salesinstalment" ("id") DEFERRABLE INITIALLY DEFERRED;
CREATE INDEX "dcp_localloading_instalment_id_4da0ae71" ON "dcp_localloading" ("instalment_id");
COMMIT;
