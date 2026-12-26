BEGIN;
--
-- Create model Cycle
--
CREATE TABLE "dcp_cycle" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "number" integer unsigned NOT NULL UNIQUE CHECK ("number" >= 0), "started_at" datetime NULL);
--
-- Create model DcpReport
--
CREATE TABLE "dcp_dcpreport" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "date" date NOT NULL, "shift_no" smallint unsigned NOT NULL CHECK ("shift_no" >= 0), "shift_group" varchar(1) NOT NULL, "cycle_day" smallint unsigned NULL CHECK ("cycle_day" >= 0), "note" varchar(200) NOT NULL, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model Batch
--
CREATE TABLE "dcp_batch" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "code" varchar(40) NOT NULL, "batch_type" varchar(40) NOT NULL, "created_at" datetime NOT NULL, "report_id" bigint NOT NULL REFERENCES "dcp_dcpreport" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model Reason
--
CREATE TABLE "dcp_reason" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "kind" varchar(4) NOT NULL, "code" varchar(40) NOT NULL, "label" varchar(120) NOT NULL, "is_active" bool NOT NULL, "created_at" datetime NOT NULL);
--
-- Create model SampleGroup
--
CREATE TABLE "dcp_samplegroup" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "code" varchar(140) NOT NULL, "default_silo" varchar(1) NOT NULL, "mc" decimal NULL, "p2o5" decimal NULL, "f_ppm" decimal NULL, "cl" decimal NULL, "bd" decimal NULL, "ca" decimal NULL, "classification" varchar(3) NOT NULL, "note" varchar(200) NOT NULL, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "cycle_id" bigint NOT NULL REFERENCES "dcp_cycle" ("id") DEFERRABLE INITIALLY DEFERRED, "rc_reason_id" bigint NULL REFERENCES "dcp_reason" ("id") DEFERRABLE INITIALLY DEFERRED, "report_id" bigint NOT NULL REFERENCES "dcp_dcpreport" ("id") DEFERRABLE INITIALLY DEFERRED, "wc_reason_id" bigint NULL REFERENCES "dcp_reason" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model Bag
--
CREATE TABLE "dcp_bag" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "number" integer unsigned NOT NULL CHECK ("number" >= 0), "silo" varchar(1) NOT NULL, "weight_kg" decimal NOT NULL, "height_cm" decimal NULL, "classification_override" varchar(3) NOT NULL, "classification" varchar(3) NOT NULL, "is_im" bool NOT NULL, "is_test" bool NOT NULL, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "batch_id" bigint NULL REFERENCES "dcp_batch" ("id") DEFERRABLE INITIALLY DEFERRED, "cycle_id" bigint NOT NULL REFERENCES "dcp_cycle" ("id") DEFERRABLE INITIALLY DEFERRED, "report_id" bigint NOT NULL REFERENCES "dcp_dcpreport" ("id") DEFERRABLE INITIALLY DEFERRED, "physical_cause_id" bigint NULL REFERENCES "dcp_reason" ("id") DEFERRABLE INITIALLY DEFERRED, "rc_reason_id" bigint NULL REFERENCES "dcp_reason" ("id") DEFERRABLE INITIALLY DEFERRED, "wc_reason_id" bigint NULL REFERENCES "dcp_reason" ("id") DEFERRABLE INITIALLY DEFERRED, "group_id" bigint NULL REFERENCES "dcp_samplegroup" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model SpecLimit
--
CREATE TABLE "dcp_speclimit" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "property" varchar(8) NOT NULL, "min_value" decimal NULL, "max_value" decimal NULL, "effective_from" date NOT NULL, "note" varchar(200) NOT NULL, "created_at" datetime NOT NULL, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED);
CREATE UNIQUE INDEX "dcp_dcpreport_date_shift_no_shift_group_f846b363_uniq" ON "dcp_dcpreport" ("date", "shift_no", "shift_group");
CREATE INDEX "dcp_dcpreport_created_by_id_d14b432f" ON "dcp_dcpreport" ("created_by_id");
CREATE UNIQUE INDEX "dcp_batch_report_id_code_a04a7133_uniq" ON "dcp_batch" ("report_id", "code");
CREATE INDEX "dcp_batch_report_id_afe09245" ON "dcp_batch" ("report_id");
CREATE UNIQUE INDEX "dcp_reason_kind_code_6d7abce1_uniq" ON "dcp_reason" ("kind", "code");
CREATE INDEX "dcp_samplegroup_created_by_id_40ee2803" ON "dcp_samplegroup" ("created_by_id");
CREATE INDEX "dcp_samplegroup_cycle_id_75b358cc" ON "dcp_samplegroup" ("cycle_id");
CREATE INDEX "dcp_samplegroup_rc_reason_id_c80b86d4" ON "dcp_samplegroup" ("rc_reason_id");
CREATE INDEX "dcp_samplegroup_report_id_fde02824" ON "dcp_samplegroup" ("report_id");
CREATE INDEX "dcp_samplegroup_wc_reason_id_f3fa39f3" ON "dcp_samplegroup" ("wc_reason_id");
CREATE UNIQUE INDEX "dcp_bag_cycle_id_number_3299dd68_uniq" ON "dcp_bag" ("cycle_id", "number");
CREATE INDEX "dcp_bag_batch_id_22ee8d3b" ON "dcp_bag" ("batch_id");
CREATE INDEX "dcp_bag_cycle_id_cf91a0d5" ON "dcp_bag" ("cycle_id");
CREATE INDEX "dcp_bag_report_id_f4ca004b" ON "dcp_bag" ("report_id");
CREATE INDEX "dcp_bag_physical_cause_id_f03aed8c" ON "dcp_bag" ("physical_cause_id");
CREATE INDEX "dcp_bag_rc_reason_id_010575c4" ON "dcp_bag" ("rc_reason_id");
CREATE INDEX "dcp_bag_wc_reason_id_50c1585d" ON "dcp_bag" ("wc_reason_id");
CREATE INDEX "dcp_bag_group_id_6088493a" ON "dcp_bag" ("group_id");
CREATE INDEX "dcp_bag_report__3a10ef_idx" ON "dcp_bag" ("report_id", "silo");
CREATE UNIQUE INDEX "dcp_speclimit_property_effective_from_408ae9d0_uniq" ON "dcp_speclimit" ("property", "effective_from");
CREATE INDEX "dcp_speclimit_created_by_id_6337c203" ON "dcp_speclimit" ("created_by_id");
COMMIT;
