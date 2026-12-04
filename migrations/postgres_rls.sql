-- Row-level security for PostgreSQL (F047). Run once after `voc init-db` on Postgres.
-- The API sets the tenant per transaction:  SET LOCAL app.tenant_id = '<tenant>';
DO $$
DECLARE t text;
BEGIN
  FOREACH t IN ARRAY ARRAY['verbatim','enrichment','dimension_label','topic','dimension_config',
                           'sync_checkpoint','label_feedback'] LOOP
    EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY', t);
    EXECUTE format('DROP POLICY IF EXISTS tenant_isolation ON %I', t);
    EXECUTE format($p$CREATE POLICY tenant_isolation ON %I
                     USING (tenant_id = current_setting('app.tenant_id', true))$p$, t);
  END LOOP;
END $$;

-- Optional: vector search (F014) once embeddings are enabled.
-- CREATE EXTENSION IF NOT EXISTS vector;
-- ALTER TABLE enrichment ADD COLUMN embedding vector(768);
