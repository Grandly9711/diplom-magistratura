-- Conformance-only overlay on authority.sql + projection.sql in an EMPTY
-- disposable template. No runtime writer. Keep persisted ordinal separate from
-- original EffectVersion so the fixture can retain deliberately damaged order
-- without sorting/repairing it. Ordinary append order still has matching values.
BEGIN;
SET LOCAL ROLE read_kernel_owner;
ALTER TABLE read_core.journal ADD COLUMN entry_effect_version bigint NOT NULL;
DO $$
DECLARE definition text;
BEGIN
  SELECT pg_catalog.pg_get_functiondef('read_api.load_finalization_document(uuid,integer,integer,uuid,uuid,uuid,uuid,text,bigint,uuid,uuid,uuid,uuid)'::regprocedure) INTO definition;
  IF pg_catalog.strpos(definition, '''EffectVersion'',j.seq') = 0 THEN
    RAISE EXCEPTION 'projection ordinal/version anchor absent';
  END IF;
  EXECUTE pg_catalog.replace(definition, '''EffectVersion'',j.seq', '''EffectVersion'',j.entry_effect_version');
END;
$$;
COMMENT ON COLUMN read_core.journal.entry_effect_version IS
  'Original journal counter, independently of persisted ordinal seq; privileged damage hooks retain both without repair. Domain Replay validates their agreement.';
RESET ROLE;
COMMIT;
