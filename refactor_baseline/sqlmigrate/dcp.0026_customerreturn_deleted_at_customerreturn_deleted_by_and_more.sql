BEGIN;
--
-- Add field deleted_at to customerreturn
--
ALTER TABLE "dcp_customerreturn" ADD COLUMN "deleted_at" datetime NULL;
--
-- Add field deleted_by to customerreturn
--
ALTER TABLE "dcp_customerreturn" ADD COLUMN "deleted_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED;
--
-- Add field edited_at to customerreturn
--
ALTER TABLE "dcp_customerreturn" ADD COLUMN "edited_at" datetime NULL;
--
-- Add field edited_by to customerreturn
--
ALTER TABLE "dcp_customerreturn" ADD COLUMN "edited_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED;
--
-- Add field deleted_at to customerreturndisposal
--
ALTER TABLE "dcp_customerreturndisposal" ADD COLUMN "deleted_at" datetime NULL;
--
-- Add field deleted_by to customerreturndisposal
--
ALTER TABLE "dcp_customerreturndisposal" ADD COLUMN "deleted_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED;
CREATE INDEX "dcp_customerreturn_deleted_by_id_d9cae61b" ON "dcp_customerreturn" ("deleted_by_id");
CREATE INDEX "dcp_customerreturn_edited_by_id_6bb74fe5" ON "dcp_customerreturn" ("edited_by_id");
CREATE INDEX "dcp_customerreturndisposal_deleted_by_id_7d2a770d" ON "dcp_customerreturndisposal" ("deleted_by_id");
COMMIT;
