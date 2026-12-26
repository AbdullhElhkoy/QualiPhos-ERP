BEGIN;
--
-- Create model CNumberSettings
--
CREATE TABLE "dcp_cnumbersettings" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "start_number" integer unsigned NOT NULL CHECK ("start_number" >= 0), "current_number" integer unsigned NOT NULL CHECK ("current_number" >= 0), "tons_per_step" integer unsigned NOT NULL CHECK ("tons_per_step" >= 0), "tons_counted" decimal NOT NULL, "updated_at" datetime NOT NULL);
--
-- Add field c_number to bag
--
ALTER TABLE "dcp_bag" ADD COLUMN "c_number" integer unsigned NULL CHECK ("c_number" >= 0);
--
-- Raw Python operation
--
-- THIS OPERATION CANNOT BE WRITTEN AS SQL
COMMIT;
