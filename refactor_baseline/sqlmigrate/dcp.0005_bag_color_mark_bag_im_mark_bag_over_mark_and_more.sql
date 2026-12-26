BEGIN;
--
-- Add field color_mark to bag
--
CREATE TABLE "new__dcp_bag" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "color_mark" varchar(1) NOT NULL, "number" integer unsigned NOT NULL CHECK ("number" >= 0), "silo" varchar(1) NOT NULL, "weight_kg" decimal NOT NULL, "height_cm" decimal NULL, "classification_override" varchar(3) NOT NULL, "classification" varchar(3) NOT NULL, "is_im" bool NOT NULL, "is_test" bool NOT NULL, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "batch_id" bigint NULL REFERENCES "dcp_batch" ("id") DEFERRABLE INITIALLY DEFERRED, "cycle_id" bigint NOT NULL REFERENCES "dcp_cycle" ("id") DEFERRABLE INITIALLY DEFERRED, "report_id" bigint NOT NULL REFERENCES "dcp_dcpreport" ("id") DEFERRABLE INITIALLY DEFERRED, "physical_cause_id" bigint NULL REFERENCES "dcp_reason" ("id") DEFERRABLE INITIALLY DEFERRED, "rc_reason_id" bigint NULL REFERENCES "dcp_reason" ("id") DEFERRABLE INITIALLY DEFERRED, "wc_reason_id" bigint NULL REFERENCES "dcp_reason" ("id") DEFERRABLE INITIALLY DEFERRED, "group_id" bigint NULL REFERENCES "dcp_samplegroup" ("id") DEFERRABLE INITIALLY DEFERRED, "rc_codes" varchar(60) NOT NULL, "wc_codes" varchar(60) NOT NULL);
INSERT INTO "new__dcp_bag" ("id", "number", "silo", "weight_kg", "height_cm", "classification_override", "classification", "is_im", "is_test", "created_at", "updated_at", "batch_id", "cycle_id", "report_id", "physical_cause_id", "rc_reason_id", "wc_reason_id", "group_id", "rc_codes", "wc_codes", "color_mark") SELECT "id", "number", "silo", "weight_kg", "height_cm", "classification_override", "classification", "is_im", "is_test", "created_at", "updated_at", "batch_id", "cycle_id", "report_id", "physical_cause_id", "rc_reason_id", "wc_reason_id", "group_id", "rc_codes", "wc_codes", '' FROM "dcp_bag";
DROP TABLE "dcp_bag";
ALTER TABLE "new__dcp_bag" RENAME TO "dcp_bag";
CREATE UNIQUE INDEX "dcp_bag_cycle_id_number_3299dd68_uniq" ON "dcp_bag" ("cycle_id", "number");
CREATE INDEX "dcp_bag_batch_id_22ee8d3b" ON "dcp_bag" ("batch_id");
CREATE INDEX "dcp_bag_cycle_id_cf91a0d5" ON "dcp_bag" ("cycle_id");
CREATE INDEX "dcp_bag_report_id_f4ca004b" ON "dcp_bag" ("report_id");
CREATE INDEX "dcp_bag_physical_cause_id_f03aed8c" ON "dcp_bag" ("physical_cause_id");
CREATE INDEX "dcp_bag_rc_reason_id_010575c4" ON "dcp_bag" ("rc_reason_id");
CREATE INDEX "dcp_bag_wc_reason_id_50c1585d" ON "dcp_bag" ("wc_reason_id");
CREATE INDEX "dcp_bag_group_id_6088493a" ON "dcp_bag" ("group_id");
CREATE INDEX "dcp_bag_report__3a10ef_idx" ON "dcp_bag" ("report_id", "silo");
--
-- Add field im_mark to bag
--
CREATE TABLE "new__dcp_bag" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "number" integer unsigned NOT NULL CHECK ("number" >= 0), "silo" varchar(1) NOT NULL, "weight_kg" decimal NOT NULL, "height_cm" decimal NULL, "classification_override" varchar(3) NOT NULL, "classification" varchar(3) NOT NULL, "is_im" bool NOT NULL, "is_test" bool NOT NULL, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "batch_id" bigint NULL REFERENCES "dcp_batch" ("id") DEFERRABLE INITIALLY DEFERRED, "cycle_id" bigint NOT NULL REFERENCES "dcp_cycle" ("id") DEFERRABLE INITIALLY DEFERRED, "report_id" bigint NOT NULL REFERENCES "dcp_dcpreport" ("id") DEFERRABLE INITIALLY DEFERRED, "physical_cause_id" bigint NULL REFERENCES "dcp_reason" ("id") DEFERRABLE INITIALLY DEFERRED, "rc_reason_id" bigint NULL REFERENCES "dcp_reason" ("id") DEFERRABLE INITIALLY DEFERRED, "wc_reason_id" bigint NULL REFERENCES "dcp_reason" ("id") DEFERRABLE INITIALLY DEFERRED, "group_id" bigint NULL REFERENCES "dcp_samplegroup" ("id") DEFERRABLE INITIALLY DEFERRED, "rc_codes" varchar(60) NOT NULL, "wc_codes" varchar(60) NOT NULL, "color_mark" varchar(1) NOT NULL, "im_mark" varchar(1) NOT NULL);
INSERT INTO "new__dcp_bag" ("id", "number", "silo", "weight_kg", "height_cm", "classification_override", "classification", "is_im", "is_test", "created_at", "updated_at", "batch_id", "cycle_id", "report_id", "physical_cause_id", "rc_reason_id", "wc_reason_id", "group_id", "rc_codes", "wc_codes", "color_mark", "im_mark") SELECT "id", "number", "silo", "weight_kg", "height_cm", "classification_override", "classification", "is_im", "is_test", "created_at", "updated_at", "batch_id", "cycle_id", "report_id", "physical_cause_id", "rc_reason_id", "wc_reason_id", "group_id", "rc_codes", "wc_codes", "color_mark", '' FROM "dcp_bag";
DROP TABLE "dcp_bag";
ALTER TABLE "new__dcp_bag" RENAME TO "dcp_bag";
CREATE UNIQUE INDEX "dcp_bag_cycle_id_number_3299dd68_uniq" ON "dcp_bag" ("cycle_id", "number");
CREATE INDEX "dcp_bag_batch_id_22ee8d3b" ON "dcp_bag" ("batch_id");
CREATE INDEX "dcp_bag_cycle_id_cf91a0d5" ON "dcp_bag" ("cycle_id");
CREATE INDEX "dcp_bag_report_id_f4ca004b" ON "dcp_bag" ("report_id");
CREATE INDEX "dcp_bag_physical_cause_id_f03aed8c" ON "dcp_bag" ("physical_cause_id");
CREATE INDEX "dcp_bag_rc_reason_id_010575c4" ON "dcp_bag" ("rc_reason_id");
CREATE INDEX "dcp_bag_wc_reason_id_50c1585d" ON "dcp_bag" ("wc_reason_id");
CREATE INDEX "dcp_bag_group_id_6088493a" ON "dcp_bag" ("group_id");
CREATE INDEX "dcp_bag_report__3a10ef_idx" ON "dcp_bag" ("report_id", "silo");
--
-- Add field over_mark to bag
--
CREATE TABLE "new__dcp_bag" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "number" integer unsigned NOT NULL CHECK ("number" >= 0), "silo" varchar(1) NOT NULL, "weight_kg" decimal NOT NULL, "height_cm" decimal NULL, "classification_override" varchar(3) NOT NULL, "classification" varchar(3) NOT NULL, "is_im" bool NOT NULL, "is_test" bool NOT NULL, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "batch_id" bigint NULL REFERENCES "dcp_batch" ("id") DEFERRABLE INITIALLY DEFERRED, "cycle_id" bigint NOT NULL REFERENCES "dcp_cycle" ("id") DEFERRABLE INITIALLY DEFERRED, "report_id" bigint NOT NULL REFERENCES "dcp_dcpreport" ("id") DEFERRABLE INITIALLY DEFERRED, "physical_cause_id" bigint NULL REFERENCES "dcp_reason" ("id") DEFERRABLE INITIALLY DEFERRED, "rc_reason_id" bigint NULL REFERENCES "dcp_reason" ("id") DEFERRABLE INITIALLY DEFERRED, "wc_reason_id" bigint NULL REFERENCES "dcp_reason" ("id") DEFERRABLE INITIALLY DEFERRED, "group_id" bigint NULL REFERENCES "dcp_samplegroup" ("id") DEFERRABLE INITIALLY DEFERRED, "rc_codes" varchar(60) NOT NULL, "wc_codes" varchar(60) NOT NULL, "color_mark" varchar(1) NOT NULL, "im_mark" varchar(1) NOT NULL, "over_mark" varchar(1) NOT NULL);
INSERT INTO "new__dcp_bag" ("id", "number", "silo", "weight_kg", "height_cm", "classification_override", "classification", "is_im", "is_test", "created_at", "updated_at", "batch_id", "cycle_id", "report_id", "physical_cause_id", "rc_reason_id", "wc_reason_id", "group_id", "rc_codes", "wc_codes", "color_mark", "im_mark", "over_mark") SELECT "id", "number", "silo", "weight_kg", "height_cm", "classification_override", "classification", "is_im", "is_test", "created_at", "updated_at", "batch_id", "cycle_id", "report_id", "physical_cause_id", "rc_reason_id", "wc_reason_id", "group_id", "rc_codes", "wc_codes", "color_mark", "im_mark", '' FROM "dcp_bag";
DROP TABLE "dcp_bag";
ALTER TABLE "new__dcp_bag" RENAME TO "dcp_bag";
CREATE UNIQUE INDEX "dcp_bag_cycle_id_number_3299dd68_uniq" ON "dcp_bag" ("cycle_id", "number");
CREATE INDEX "dcp_bag_batch_id_22ee8d3b" ON "dcp_bag" ("batch_id");
CREATE INDEX "dcp_bag_cycle_id_cf91a0d5" ON "dcp_bag" ("cycle_id");
CREATE INDEX "dcp_bag_report_id_f4ca004b" ON "dcp_bag" ("report_id");
CREATE INDEX "dcp_bag_physical_cause_id_f03aed8c" ON "dcp_bag" ("physical_cause_id");
CREATE INDEX "dcp_bag_rc_reason_id_010575c4" ON "dcp_bag" ("rc_reason_id");
CREATE INDEX "dcp_bag_wc_reason_id_50c1585d" ON "dcp_bag" ("wc_reason_id");
CREATE INDEX "dcp_bag_group_id_6088493a" ON "dcp_bag" ("group_id");
CREATE INDEX "dcp_bag_report__3a10ef_idx" ON "dcp_bag" ("report_id", "silo");
--
-- Add field color_mark to samplegroup
--
CREATE TABLE "new__dcp_samplegroup" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "code" varchar(140) NOT NULL, "default_silo" varchar(1) NOT NULL, "mc" decimal NULL, "p2o5" decimal NULL, "f_ppm" decimal NULL, "cl" decimal NULL, "bd" decimal NULL, "ca" decimal NULL, "classification" varchar(3) NOT NULL, "note" varchar(200) NOT NULL, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "cycle_id" bigint NOT NULL REFERENCES "dcp_cycle" ("id") DEFERRABLE INITIALLY DEFERRED, "rc_reason_id" bigint NULL REFERENCES "dcp_reason" ("id") DEFERRABLE INITIALLY DEFERRED, "report_id" bigint NOT NULL REFERENCES "dcp_dcpreport" ("id") DEFERRABLE INITIALLY DEFERRED, "wc_reason_id" bigint NULL REFERENCES "dcp_reason" ("id") DEFERRABLE INITIALLY DEFERRED, "rc_codes" varchar(60) NOT NULL, "wc_codes" varchar(60) NOT NULL, "color_mark" varchar(1) NOT NULL);
INSERT INTO "new__dcp_samplegroup" ("id", "code", "default_silo", "mc", "p2o5", "f_ppm", "cl", "bd", "ca", "classification", "note", "created_at", "updated_at", "created_by_id", "cycle_id", "rc_reason_id", "report_id", "wc_reason_id", "rc_codes", "wc_codes", "color_mark") SELECT "id", "code", "default_silo", "mc", "p2o5", "f_ppm", "cl", "bd", "ca", "classification", "note", "created_at", "updated_at", "created_by_id", "cycle_id", "rc_reason_id", "report_id", "wc_reason_id", "rc_codes", "wc_codes", '' FROM "dcp_samplegroup";
DROP TABLE "dcp_samplegroup";
ALTER TABLE "new__dcp_samplegroup" RENAME TO "dcp_samplegroup";
CREATE INDEX "dcp_samplegroup_created_by_id_40ee2803" ON "dcp_samplegroup" ("created_by_id");
CREATE INDEX "dcp_samplegroup_cycle_id_75b358cc" ON "dcp_samplegroup" ("cycle_id");
CREATE INDEX "dcp_samplegroup_rc_reason_id_c80b86d4" ON "dcp_samplegroup" ("rc_reason_id");
CREATE INDEX "dcp_samplegroup_report_id_fde02824" ON "dcp_samplegroup" ("report_id");
CREATE INDEX "dcp_samplegroup_wc_reason_id_f3fa39f3" ON "dcp_samplegroup" ("wc_reason_id");
--
-- Add field im_mark to samplegroup
--
CREATE TABLE "new__dcp_samplegroup" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "code" varchar(140) NOT NULL, "default_silo" varchar(1) NOT NULL, "mc" decimal NULL, "p2o5" decimal NULL, "f_ppm" decimal NULL, "cl" decimal NULL, "bd" decimal NULL, "ca" decimal NULL, "classification" varchar(3) NOT NULL, "note" varchar(200) NOT NULL, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "cycle_id" bigint NOT NULL REFERENCES "dcp_cycle" ("id") DEFERRABLE INITIALLY DEFERRED, "rc_reason_id" bigint NULL REFERENCES "dcp_reason" ("id") DEFERRABLE INITIALLY DEFERRED, "report_id" bigint NOT NULL REFERENCES "dcp_dcpreport" ("id") DEFERRABLE INITIALLY DEFERRED, "wc_reason_id" bigint NULL REFERENCES "dcp_reason" ("id") DEFERRABLE INITIALLY DEFERRED, "rc_codes" varchar(60) NOT NULL, "wc_codes" varchar(60) NOT NULL, "color_mark" varchar(1) NOT NULL, "im_mark" varchar(1) NOT NULL);
INSERT INTO "new__dcp_samplegroup" ("id", "code", "default_silo", "mc", "p2o5", "f_ppm", "cl", "bd", "ca", "classification", "note", "created_at", "updated_at", "created_by_id", "cycle_id", "rc_reason_id", "report_id", "wc_reason_id", "rc_codes", "wc_codes", "color_mark", "im_mark") SELECT "id", "code", "default_silo", "mc", "p2o5", "f_ppm", "cl", "bd", "ca", "classification", "note", "created_at", "updated_at", "created_by_id", "cycle_id", "rc_reason_id", "report_id", "wc_reason_id", "rc_codes", "wc_codes", "color_mark", '' FROM "dcp_samplegroup";
DROP TABLE "dcp_samplegroup";
ALTER TABLE "new__dcp_samplegroup" RENAME TO "dcp_samplegroup";
CREATE INDEX "dcp_samplegroup_created_by_id_40ee2803" ON "dcp_samplegroup" ("created_by_id");
CREATE INDEX "dcp_samplegroup_cycle_id_75b358cc" ON "dcp_samplegroup" ("cycle_id");
CREATE INDEX "dcp_samplegroup_rc_reason_id_c80b86d4" ON "dcp_samplegroup" ("rc_reason_id");
CREATE INDEX "dcp_samplegroup_report_id_fde02824" ON "dcp_samplegroup" ("report_id");
CREATE INDEX "dcp_samplegroup_wc_reason_id_f3fa39f3" ON "dcp_samplegroup" ("wc_reason_id");
--
-- Add field over_mark to samplegroup
--
CREATE TABLE "new__dcp_samplegroup" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "code" varchar(140) NOT NULL, "default_silo" varchar(1) NOT NULL, "mc" decimal NULL, "p2o5" decimal NULL, "f_ppm" decimal NULL, "cl" decimal NULL, "bd" decimal NULL, "ca" decimal NULL, "classification" varchar(3) NOT NULL, "note" varchar(200) NOT NULL, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "cycle_id" bigint NOT NULL REFERENCES "dcp_cycle" ("id") DEFERRABLE INITIALLY DEFERRED, "rc_reason_id" bigint NULL REFERENCES "dcp_reason" ("id") DEFERRABLE INITIALLY DEFERRED, "report_id" bigint NOT NULL REFERENCES "dcp_dcpreport" ("id") DEFERRABLE INITIALLY DEFERRED, "wc_reason_id" bigint NULL REFERENCES "dcp_reason" ("id") DEFERRABLE INITIALLY DEFERRED, "rc_codes" varchar(60) NOT NULL, "wc_codes" varchar(60) NOT NULL, "color_mark" varchar(1) NOT NULL, "im_mark" varchar(1) NOT NULL, "over_mark" varchar(1) NOT NULL);
INSERT INTO "new__dcp_samplegroup" ("id", "code", "default_silo", "mc", "p2o5", "f_ppm", "cl", "bd", "ca", "classification", "note", "created_at", "updated_at", "created_by_id", "cycle_id", "rc_reason_id", "report_id", "wc_reason_id", "rc_codes", "wc_codes", "color_mark", "im_mark", "over_mark") SELECT "id", "code", "default_silo", "mc", "p2o5", "f_ppm", "cl", "bd", "ca", "classification", "note", "created_at", "updated_at", "created_by_id", "cycle_id", "rc_reason_id", "report_id", "wc_reason_id", "rc_codes", "wc_codes", "color_mark", "im_mark", '' FROM "dcp_samplegroup";
DROP TABLE "dcp_samplegroup";
ALTER TABLE "new__dcp_samplegroup" RENAME TO "dcp_samplegroup";
CREATE INDEX "dcp_samplegroup_created_by_id_40ee2803" ON "dcp_samplegroup" ("created_by_id");
CREATE INDEX "dcp_samplegroup_cycle_id_75b358cc" ON "dcp_samplegroup" ("cycle_id");
CREATE INDEX "dcp_samplegroup_rc_reason_id_c80b86d4" ON "dcp_samplegroup" ("rc_reason_id");
CREATE INDEX "dcp_samplegroup_report_id_fde02824" ON "dcp_samplegroup" ("report_id");
CREATE INDEX "dcp_samplegroup_wc_reason_id_f3fa39f3" ON "dcp_samplegroup" ("wc_reason_id");
COMMIT;
