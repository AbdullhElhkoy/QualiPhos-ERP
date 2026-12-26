BEGIN;
--
-- Add field mc to bag
--
ALTER TABLE "dcp_bag" ADD COLUMN "mc" decimal NULL;
--
-- Add field p2o5 to bag
--
ALTER TABLE "dcp_bag" ADD COLUMN "p2o5" decimal NULL;
--
-- Add field f_ppm to bag
--
ALTER TABLE "dcp_bag" ADD COLUMN "f_ppm" decimal NULL;
--
-- Add field cl to bag
--
ALTER TABLE "dcp_bag" ADD COLUMN "cl" decimal NULL;
--
-- Add field bd to bag
--
ALTER TABLE "dcp_bag" ADD COLUMN "bd" decimal NULL;
--
-- Add field ca to bag
--
ALTER TABLE "dcp_bag" ADD COLUMN "ca" decimal NULL;
--
-- Add field bag to chemistryedit
--
ALTER TABLE "dcp_chemistryedit" ADD COLUMN "bag_id" bigint NULL REFERENCES "dcp_bag" ("id") DEFERRABLE INITIALLY DEFERRED;
CREATE INDEX "dcp_chemistryedit_bag_id_33ce0759" ON "dcp_chemistryedit" ("bag_id");
COMMIT;
