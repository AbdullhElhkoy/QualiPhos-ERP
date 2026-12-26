BEGIN;
--
-- Create model NoteEdit
--
CREATE TABLE "dcp_noteedit" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "edited_at" datetime NOT NULL, "old_value" varchar(200) NOT NULL, "new_value" varchar(200) NOT NULL, "group_id" bigint NOT NULL REFERENCES "dcp_samplegroup" ("id") DEFERRABLE INITIALLY DEFERRED, "edited_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED);
CREATE INDEX "dcp_noteedit_group_id_fa5f67c9" ON "dcp_noteedit" ("group_id");
CREATE INDEX "dcp_noteedit_edited_by_id_b80b208a" ON "dcp_noteedit" ("edited_by_id");
COMMIT;
