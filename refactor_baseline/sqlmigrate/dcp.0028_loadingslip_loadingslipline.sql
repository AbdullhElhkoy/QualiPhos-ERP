BEGIN;
--
-- Create model LoadingSlip
--
CREATE TABLE "dcp_loadingslip" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "section" varchar(14) NOT NULL, "date" date NOT NULL, "product" varchar(40) NOT NULL, "country" varchar(60) NOT NULL, "customer_name" varchar(120) NOT NULL, "dom_exp" varchar(10) NOT NULL, "packing" varchar(40) NOT NULL, "bn" varchar(40) NOT NULL, "net_wt" decimal NOT NULL, "gross_wt" decimal NOT NULL, "premission_no" varchar(40) NOT NULL, "batch_no" varchar(40) NOT NULL, "note" varchar(200) NOT NULL, "created_at" datetime NOT NULL, "created_by_id" bigint NULL REFERENCES "accounts_user" ("id") DEFERRABLE INITIALLY DEFERRED, "instalment_id" bigint NULL REFERENCES "dcp_salesinstalment" ("id") DEFERRABLE INITIALLY DEFERRED, "notification_id" bigint NULL REFERENCES "dcp_salesnotification" ("id") DEFERRABLE INITIALLY DEFERRED, "report_id" bigint NULL REFERENCES "dcp_dcpreport" ("id") DEFERRABLE INITIALLY DEFERRED);
--
-- Create model LoadingSlipLine
--
CREATE TABLE "dcp_loadingslipline" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "container_no" varchar(40) NOT NULL, "bags_numbers" text NOT NULL, "position" integer unsigned NOT NULL CHECK ("position" >= 0), "slip_id" bigint NOT NULL REFERENCES "dcp_loadingslip" ("id") DEFERRABLE INITIALLY DEFERRED);
CREATE INDEX "dcp_loadingslip_created_by_id_c6f63b7e" ON "dcp_loadingslip" ("created_by_id");
CREATE INDEX "dcp_loadingslip_instalment_id_5981ef34" ON "dcp_loadingslip" ("instalment_id");
CREATE INDEX "dcp_loadingslip_notification_id_440b337e" ON "dcp_loadingslip" ("notification_id");
CREATE INDEX "dcp_loadingslip_report_id_d7f88430" ON "dcp_loadingslip" ("report_id");
CREATE INDEX "dcp_loadingslipline_slip_id_d31a0e47" ON "dcp_loadingslipline" ("slip_id");
COMMIT;
