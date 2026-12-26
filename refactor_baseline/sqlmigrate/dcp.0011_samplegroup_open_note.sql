BEGIN;
--
-- Add field open_note to samplegroup
--
CREATE TABLE "new__dcp_samplegroup" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "open_note" text NOT NULL, "code" varchar(140) NOT NULL, "default_silo" varchar(1) NOT NULL, "mc" decimal NULL, "p2o5" decimal NULL, "f_ppm" decimal NULL, "cl" decimal NULL, "bd" decimal NULL, "ca" decimal NULL, "classification" varchar(3) NOT NULL, "note" varchar(200) NOT NULL, "created_at" datetime NOT NULL, "updated_at" datetime NOT NULL, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "cycle_id" bigint NOT NULL REFERENCES "dcp_cycle" ("id") DEFERRABLE INITIALLY DEFERRED, "rc_reason_id" bigint NULL REFERENCES "dcp_reason" ("id") DEFERRABLE INITIALLY DEFERRED, "report_id" bigint NOT NULL REFERENCES "dcp_dcpreport" ("id") DEFERRABLE INITIALLY DEFERRED, "wc_reason_id" bigint NULL REFERENCES "dcp_reason" ("id") DEFERRABLE INITIALLY DEFERRED, "rc_codes" varchar(60) NOT NULL, "wc_codes" varchar(60) NOT NULL, "color_mark" varchar(1) NOT NULL, "im_mark" varchar(1) NOT NULL, "over_mark" varchar(1) NOT NULL);
INSERT INTO "new__dcp_samplegroup" ("id", "code", "default_silo", "mc", "p2o5", "f_ppm", "cl", "bd", "ca", "classification", "note", "created_at", "updated_at", "created_by_id", "cycle_id", "rc_reason_id", "report_id", "wc_reason_id", "rc_codes", "wc_codes", "color_mark", "im_mark", "over_mark", "open_note") SELECT "id", "code", "default_silo", "mc", "p2o5", "f_ppm", "cl", "bd", "ca", "classification", "note", "created_at", "updated_at", "created_by_id", "cycle_id", "rc_reason_id", "report_id", "wc_reason_id", "rc_codes", "wc_codes", "color_mark", "im_mark", "over_mark", '' FROM "dcp_samplegroup";
DROP TABLE "dcp_samplegroup";
ALTER TABLE "new__dcp_samplegroup" RENAME TO "dcp_samplegroup";
CREATE INDEX "dcp_samplegroup_created_by_id_40ee2803" ON "dcp_samplegroup" ("created_by_id");
CREATE INDEX "dcp_samplegroup_cycle_id_75b358cc" ON "dcp_samplegroup" ("cycle_id");
CREATE INDEX "dcp_samplegroup_rc_reason_id_c80b86d4" ON "dcp_samplegroup" ("rc_reason_id");
CREATE INDEX "dcp_samplegroup_report_id_fde02824" ON "dcp_samplegroup" ("report_id");
CREATE INDEX "dcp_samplegroup_wc_reason_id_f3fa39f3" ON "dcp_samplegroup" ("wc_reason_id");
COMMIT;
