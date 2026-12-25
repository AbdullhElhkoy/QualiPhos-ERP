BEGIN;
--
-- Add field can_enter_notices to user
--
CREATE TABLE "new__accounts_user" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "can_enter_notices" bool NOT NULL, "password" varchar(128) NOT NULL, "last_login" datetime NULL, "is_superuser" bool NOT NULL, "username" varchar(150) NOT NULL UNIQUE, "first_name" varchar(150) NOT NULL, "last_name" varchar(150) NOT NULL, "email" varchar(254) NOT NULL, "is_staff" bool NOT NULL, "is_active" bool NOT NULL, "date_joined" datetime NOT NULL, "role" varchar(20) NOT NULL, "shift_group" varchar(1) NOT NULL, "theme" varchar(8) NOT NULL);
INSERT INTO "new__accounts_user" ("id", "password", "last_login", "is_superuser", "username", "first_name", "last_name", "email", "is_staff", "is_active", "date_joined", "role", "shift_group", "theme", "can_enter_notices") SELECT "id", "password", "last_login", "is_superuser", "username", "first_name", "last_name", "email", "is_staff", "is_active", "date_joined", "role", "shift_group", "theme", 0 FROM "accounts_user";
DROP TABLE "accounts_user";
ALTER TABLE "new__accounts_user" RENAME TO "accounts_user";
COMMIT;
