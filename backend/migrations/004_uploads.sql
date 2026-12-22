-- A version is immutable. Do not place blobs on the version listing path.
ALTER TABLE document_versions ADD COLUMN filename text,
    ADD COLUMN processing_status text CHECK (processing_status IN ('READY','ILLEGIBLE')),
    ADD COLUMN byte_size integer CHECK (byte_size BETWEEN 1 AND 10485760);

CREATE TABLE version_files (
    matter_id uuid,
    version_id uuid,
    original bytea NOT NULL CHECK (octet_length(original) BETWEEN 1 AND 10485760),
    segments jsonb NOT NULL CHECK (jsonb_typeof(segments) = 'array'),
    PRIMARY KEY (matter_id, version_id),
    FOREIGN KEY (matter_id, version_id) REFERENCES document_versions
);
ALTER TABLE version_files ENABLE ROW LEVEL SECURITY;
CREATE POLICY member_read ON version_files FOR SELECT
    USING (matter_id IN (SELECT matter_id FROM memberships));
GRANT SELECT ON version_files TO lawai_runtime;

DO $$
DECLARE t text;
BEGIN
    FOREACH t IN ARRAY ARRAY['documents','document_versions','version_files']
    LOOP
        EXECUTE format('CREATE POLICY member_upload ON %I FOR INSERT
                        WITH CHECK (matter_id IN (SELECT matter_id FROM memberships))', t);
        EXECUTE format('GRANT INSERT ON %I TO lawai_runtime', t);
    END LOOP;
END $$;
CREATE POLICY upload_log ON audit_logs FOR INSERT
    WITH CHECK ((matter_id, user_id) IN (SELECT matter_id, user_id FROM memberships));
GRANT INSERT ON audit_logs TO lawai_runtime;
