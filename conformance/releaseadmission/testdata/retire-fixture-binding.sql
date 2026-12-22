-- This is the outside owner's input in the local experiment. It updates only
-- the enrolled fixture row. Retain itself has no write capability on bindings.
BEGIN;
SELECT pg_get_userbyid(relowner) AS binding_table_owner FROM pg_class
WHERE oid='pipeline_core.resource_bindings'::regclass \gset
SET LOCAL ROLE :"binding_table_owner";
WITH changed AS (
    UPDATE pipeline_core.resource_bindings AS b
    SET state='retired', state_version=b.state_version+1, updated_at=clock_timestamp()
    WHERE b.binding_id=:'binding_id' AND b.owner_instance_id=:'owner_instance_id'
      AND b.established_by_operation=:'established_by_operation' AND b.resource_id=:'resource_id'
      AND b.state_version=:'state_version' AND b.state='active'
    RETURNING b.*
)
SELECT jsonb_build_object('binding',to_jsonb(changed),'changed_at',clock_timestamp(),
    'session_user',SESSION_USER,'role',CURRENT_USER,'table_owner',:'binding_table_owner',
    'retain_can_update',has_table_privilege('fixture_retain','pipeline_core.resource_bindings','UPDATE'))
FROM changed;
COMMIT;
