-- Retain historical decisions, but require a current matter partner for new waivers.
CREATE POLICY partner_waiver ON audit_logs AS RESTRICTIVE FOR INSERT
WITH CHECK (action <> 'internal_gate_waived' OR
    (matter_id,user_id) IN (SELECT matter_id,user_id FROM memberships WHERE role='partner'));

ALTER TABLE approvals ADD COLUMN risk text CHECK (risk IN ('Low','Medium','High','Critical'));
CREATE POLICY partner_decision ON approvals FOR INSERT
WITH CHECK (
    risk IS NOT NULL AND
    (matter_id,user_id) IN (SELECT matter_id,user_id FROM memberships WHERE role='partner')
    AND (NOT approved OR EXISTS (
        SELECT 1 FROM findings f
        WHERE f.matter_id=approvals.matter_id AND f.code=approvals.finding_code
        AND (f.verification_status NOT IN ('CONFLICTED','MISSING','ILLEGIBLE')
            OR EXISTS (SELECT 1 FROM audit_logs a
                       WHERE a.matter_id=f.matter_id AND a.finding_code=f.code
                       AND a.action='internal_gate_waived'))
    ))
);
GRANT INSERT ON approvals TO lawai_runtime;
CREATE INDEX approval_history ON approvals (matter_id,finding_code,created_at DESC);
