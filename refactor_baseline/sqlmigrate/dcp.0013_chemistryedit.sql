BEGIN;
--
-- Create model ChemistryEdit
--
CREATE TABLE "dcp_chemistryedit" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "edited_at" datetime NOT NULL, "param" varchar(12) NOT NULL, "old_value" varchar(40) NOT NULL, "new_value" varchar(40) NOT NULL, "group_id" bigint NOT NULL REFERENCES "dcp_samplegroup" ("id") DEFERRABLE INITIALLY DEFERRED, "edited_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED);
CREATE INDEX "dcp_chemistryedit_group_id_cfac62fd" ON "dcp_chemistryedit" ("group_id");
CREATE INDEX "dcp_chemistryedit_edited_by_id_43956298" ON "dcp_chemistryedit" ("edited_by_id");
COMMIT;
