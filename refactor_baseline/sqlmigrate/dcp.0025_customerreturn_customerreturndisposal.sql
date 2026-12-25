BEGIN;
--
-- Create model CustomerReturn
--
CREATE TABLE "dcp_customerreturn" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "customer_name" varchar(120) NOT NULL, "returned_on" date NOT NULL, "tons" decimal NOT NULL, "note" varchar(200) NOT NULL, "created_at" datetime NOT NULL, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "customer_id" bigint NULL REFERENCES "dcp_customer" ("id") DEFERRABLE INITIALLY DEFERRED, "report_id" bigint NULL REFERENCES "dcp_dcpreport" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model CustomerReturnDisposal
--
CREATE TABLE "dcp_customerreturndisposal" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "kind" varchar(8) NOT NULL, "tons" decimal NOT NULL, "disposed_on" date NOT NULL, "note" varchar(200) NOT NULL, "created_at" datetime NOT NULL, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "customer_return_id" bigint NOT NULL REFERENCES "dcp_customerreturn" ("id") DEFERRABLE INITIALLY DEFERRED);
CREATE INDEX "dcp_customerreturn_created_by_id_b9bcc833" ON "dcp_customerreturn" ("created_by_id");
CREATE INDEX "dcp_customerreturn_customer_id_7e38d903" ON "dcp_customerreturn" ("customer_id");
CREATE INDEX "dcp_customerreturn_report_id_a0205275" ON "dcp_customerreturn" ("report_id");
CREATE INDEX "dcp_customerreturndisposal_created_by_id_f8578ab3" ON "dcp_customerreturndisposal" ("created_by_id");
CREATE INDEX "dcp_customerreturndisposal_customer_return_id_c446d960" ON "dcp_customerreturndisposal" ("customer_return_id");
COMMIT;
