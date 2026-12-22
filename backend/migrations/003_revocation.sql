-- Retain historical approval and audit references after access is withdrawn.
ALTER TABLE memberships ADD COLUMN active boolean NOT NULL DEFAULT true;
ALTER POLICY my_memberships ON memberships
    USING (active AND user_id IN (
        SELECT user_id FROM sessions WHERE expires_at > statement_timestamp()
    ));
