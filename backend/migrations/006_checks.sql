CREATE TABLE check_runs (
    matter_id uuid,
    id uuid DEFAULT gen_random_uuid(),
    user_id uuid NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    facts jsonb NOT NULL,
    checks jsonb NOT NULL,
    PRIMARY KEY (matter_id,id),
    FOREIGN KEY (matter_id,user_id) REFERENCES memberships
);
ALTER TABLE check_runs ENABLE ROW LEVEL SECURITY;
CREATE POLICY member_read ON check_runs FOR SELECT
    USING (matter_id IN (SELECT matter_id FROM memberships));
CREATE POLICY member_run ON check_runs FOR INSERT
    WITH CHECK ((matter_id,user_id) IN (SELECT matter_id,user_id FROM memberships));
GRANT SELECT, INSERT ON check_runs TO lawai_runtime;

-- A waiver is itself an append-only audit event. No write access to the underlying defect.
ALTER TABLE audit_logs
    ADD COLUMN check_run_id uuid,
    ADD COLUMN check_key text,
    ADD COLUMN finding_code text,
    ADD COLUMN reason text,
    ADD FOREIGN KEY (matter_id,check_run_id) REFERENCES check_runs,
    ADD FOREIGN KEY (matter_id,finding_code) REFERENCES findings,
    ADD UNIQUE (matter_id,check_run_id,check_key),
    ADD UNIQUE (matter_id,finding_code),
    ADD CHECK (
        (action <> 'internal_gate_waived' AND num_nonnulls(check_run_id,check_key,finding_code,reason)=0)
        OR (action = 'internal_gate_waived' AND reason IS NOT NULL
            AND length(reason) BETWEEN 1 AND 1000 AND reason ~ '[^[:space:]]'
            AND ((check_run_id IS NOT NULL AND check_key IS NOT NULL AND finding_code IS NULL)
                OR (check_run_id IS NULL AND check_key IS NULL AND finding_code IS NOT NULL)))
    );

-- Restrict the existing general audit insert policy for waiver events.
CREATE POLICY waiver_authority ON audit_logs AS RESTRICTIVE FOR INSERT
WITH CHECK (action <> 'internal_gate_waived' OR (
    (matter_id,user_id) IN (SELECT matter_id,user_id FROM memberships
                            WHERE role IN ('partner','deal_lead'))
    AND (EXISTS (SELECT 1 FROM check_runs r WHERE r.matter_id=audit_logs.matter_id
            AND r.id=audit_logs.check_run_id
            AND r.checks -> audit_logs.check_key ->> 'gate' = 'BLOCKED_PENDING_EVIDENCE')
        OR EXISTS (SELECT 1 FROM findings f WHERE f.matter_id=audit_logs.matter_id
            AND f.code=audit_logs.finding_code AND f.verification_status IN ('CONFLICTED','MISSING')))
));
