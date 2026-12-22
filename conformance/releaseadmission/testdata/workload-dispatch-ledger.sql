-- Independent snapshot of the fixture's exact operation, attempt and joined lane.
SELECT jsonb_build_object(
    'operation', o.state, 'closure', c.reason, 'closed_by', c.requested_by,
    'attempt', a.state, 'version', a.state_version, 'dispatch', a.dispatch_status,
    'dispatched_at', a.dispatched_at, 'observed_effect', a.observed_effect_status,
    'preparation', p.command_id, 'gate_preparation', g.command_ref,
    'marker', m.marker_id, 'gate_marker', gm.marker_id,
    'uses', coalesce((SELECT jsonb_agg(u.state ORDER BY u.ledger_version) FROM aprime_gate.use_events u
        WHERE (u.store_uuid,u.cluster_id,u.marker_id)=(gm.store_uuid,gm.cluster_id,gm.marker_id)), '[]'),
    'holds', (SELECT count(*) FROM aprime_gate.holds h
        WHERE (h.store_uuid,h.cluster_id,h.attempt_id)=(l.store_uuid,l.cluster_id,g.attempt_id)),
    'budgets', (SELECT jsonb_object_agg(b.budget_kind,jsonb_build_array(b.reserved_value,b.consumed_value))
        FROM pipeline_core.budget_accounts b WHERE b.episode_id=p.episode_id),
    'terminations', (SELECT count(*) FROM pipeline_admission.attempt_terminations t WHERE t.attempt_id=a.attempt_id))
FROM pipeline_core.effect_attempts a
JOIN pipeline_core.effects e USING(effect_id)
JOIN pipeline_core.operations o USING(operation_id)
LEFT JOIN pipeline_admission.operation_closures c USING(operation_id)
JOIN pipeline_admission.dispatch_preparations p USING(attempt_id)
JOIN pipeline_admission.dispatch_lanes l USING(lane_id)
LEFT JOIN aprime_gate.prepared_attempts g
    ON (g.store_uuid,g.cluster_id,g.attempt_id)=(l.store_uuid,l.cluster_id,a.attempt_id::text)
LEFT JOIN pipeline_admission.dispatch_markers m ON m.attempt_id=a.attempt_id
LEFT JOIN aprime_gate.markers gm
    ON (gm.store_uuid,gm.cluster_id,gm.attempt_id)=(g.store_uuid,g.cluster_id,g.attempt_id)
WHERE a.attempt_id=:'aid' AND e.effect_id=:'eid' AND o.operation_id=:'op';
