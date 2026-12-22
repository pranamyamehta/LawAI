-- Only the migration owner can provision users, roles or matter data.
ALTER TABLE users ENABLE ROW LEVEL SECURITY;
CREATE POLICY login_lookup ON users FOR SELECT
    USING (username = current_setting('app.username', true));
GRANT SELECT ON users TO lawai_runtime;

ALTER TABLE sessions ENABLE ROW LEVEL SECURITY;
CREATE POLICY own_token ON sessions
    USING (digest = decode(current_setting('app.digest', true), 'hex'))
    WITH CHECK (user_id IN (SELECT id FROM users));
GRANT SELECT, INSERT, DELETE ON sessions TO lawai_runtime;

-- Resolve the actor from a live session on every statement.
ALTER TABLE memberships ENABLE ROW LEVEL SECURITY;
CREATE POLICY my_memberships ON memberships FOR SELECT
    USING (user_id IN (SELECT user_id FROM sessions WHERE expires_at > statement_timestamp()));
GRANT SELECT ON memberships TO lawai_runtime;

ALTER TABLE matters ENABLE ROW LEVEL SECURITY;
CREATE POLICY my_matters ON matters FOR SELECT
    USING (id IN (SELECT matter_id FROM memberships));
GRANT SELECT ON matters TO lawai_runtime;

DO $$
DECLARE t text;
BEGIN
    FOREACH t IN ARRAY ARRAY['documents','document_versions','findings','rfis',
                             'finding_rfis','approvals','audit_logs']
    LOOP
        EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY', t);
        EXECUTE format('CREATE POLICY member_read ON %I FOR SELECT
                        USING (matter_id IN (SELECT matter_id FROM memberships))', t);
        EXECUTE format('GRANT SELECT ON %I TO lawai_runtime', t);
    END LOOP;
END $$;
