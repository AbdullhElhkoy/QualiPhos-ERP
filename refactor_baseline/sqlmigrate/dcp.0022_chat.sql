BEGIN;
--
-- Create model ChatRoom
--
CREATE TABLE "dcp_chatroom" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "kind" varchar(10) NOT NULL, "shift_group" varchar(1) NOT NULL, "dm_key" varchar(20) NOT NULL, "created_at" datetime NOT NULL);
--
-- Create model ChatMessage
--
CREATE TABLE "dcp_chatmessage" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "text" text NOT NULL, "created_at" datetime NOT NULL, "author_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "room_id" integer NOT NULL REFERENCES "dcp_chatroom" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model ChatRead
--
CREATE TABLE "dcp_chatread" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "last_read_at" datetime NOT NULL, "room_id" integer NOT NULL REFERENCES "dcp_chatroom" ("id") DEFERRABLE INITIALLY DEFERRED, "user_id" bigint NOT NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED);
CREATE INDEX "dcp_chatroom_dm_key_7db8129e" ON "dcp_chatroom" ("dm_key");
CREATE INDEX "dcp_chatmessage_author_id_b61d74ce" ON "dcp_chatmessage" ("author_id");
CREATE INDEX "dcp_chatmessage_room_id_3cbe2e6f" ON "dcp_chatmessage" ("room_id");
CREATE UNIQUE INDEX "dcp_chatread_room_id_user_id_3afe59e0_uniq" ON "dcp_chatread" ("room_id", "user_id");
CREATE INDEX "dcp_chatread_room_id_19efd237" ON "dcp_chatread" ("room_id");
CREATE INDEX "dcp_chatread_user_id_7f922976" ON "dcp_chatread" ("user_id");
COMMIT;
