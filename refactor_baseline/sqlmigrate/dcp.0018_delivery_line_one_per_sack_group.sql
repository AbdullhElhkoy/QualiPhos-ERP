BEGIN;
--
-- Create constraint dcp_delivery_line_one_per_sack_group on model deliveryline
--
CREATE UNIQUE INDEX "dcp_delivery_line_one_per_sack_group" ON "dcp_deliveryline" ("sack_group_id") WHERE "sack_group_id" IS NOT NULL;
COMMIT;
