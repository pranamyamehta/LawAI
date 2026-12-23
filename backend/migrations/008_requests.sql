-- Only drafts within a currently assigned matter. No update or delete grant.
CREATE POLICY member_request ON rfis FOR INSERT
    WITH CHECK (matter_id IN (SELECT matter_id FROM memberships));
CREATE POLICY member_link ON finding_rfis FOR INSERT
    WITH CHECK (matter_id IN (SELECT matter_id FROM memberships));
GRANT INSERT ON rfis, finding_rfis TO lawai_runtime;
