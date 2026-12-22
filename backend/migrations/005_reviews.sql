CREATE TABLE reviews (
    matter_id uuid NOT NULL,
    id uuid DEFAULT gen_random_uuid(),
    user_id uuid NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    result jsonb NOT NULL,
    PRIMARY KEY (matter_id, id),
    FOREIGN KEY (matter_id,user_id) REFERENCES memberships
);
ALTER TABLE reviews ENABLE ROW LEVEL SECURITY;
CREATE POLICY member_read ON reviews FOR SELECT
    USING (matter_id IN (SELECT matter_id FROM memberships));
CREATE POLICY member_review ON reviews FOR INSERT
    WITH CHECK ((matter_id,user_id) IN (SELECT matter_id,user_id FROM memberships));
GRANT SELECT, INSERT ON reviews TO lawai_runtime;

ALTER TABLE findings ADD COLUMN review_id uuid,
    ADD COLUMN workstream smallint CHECK (workstream BETWEEN 1 AND 12),
    ADD COLUMN citations jsonb,
    ADD COLUMN statute_tag text CHECK (statute_tag IN
        ('[VERIFIED_SOURCE]', '[STATUTE_CHECK_REQUIRED]', '[STATE_LAW_VERIFY]')),
    ADD FOREIGN KEY (matter_id, review_id) REFERENCES reviews,
    ADD CHECK (review_id IS NULL OR
        (version_id IS NOT NULL AND workstream IS NOT NULL AND citations IS NOT NULL
         AND jsonb_array_length(citations) > 0 AND verification_status <> 'VERIFIED'
         AND statute_tag IS DISTINCT FROM '[VERIFIED_SOURCE]'));
CREATE POLICY member_finding ON findings FOR INSERT
    WITH CHECK (review_id IS NOT NULL AND matter_id IN (SELECT matter_id FROM memberships));
GRANT INSERT ON findings TO lawai_runtime;
