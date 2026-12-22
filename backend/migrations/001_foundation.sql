CREATE TYPE role_name AS ENUM ('associate', 'partner', 'deal_lead');
CREATE TYPE evidence_tier AS ENUM ('EXCERPT','EXECUTED_DOC','REGISTRY','MGMT_CLAIM');
CREATE TYPE verification_status AS ENUM ('VERIFIED','UNVERIFIED','CONFLICTED','ILLEGIBLE','MISSING');

CREATE TABLE users (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    username text NOT NULL UNIQUE,
    password_hash text NOT NULL
);
CREATE TABLE sessions (
    digest bytea PRIMARY KEY,
    user_id uuid NOT NULL REFERENCES users ON DELETE CASCADE,
    expires_at timestamptz NOT NULL DEFAULT now() + interval '8 hours'
);
CREATE TABLE matters (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    name text NOT NULL
);
CREATE TABLE memberships (
    matter_id uuid REFERENCES matters,
    user_id uuid REFERENCES users,
    role role_name NOT NULL,
    PRIMARY KEY (matter_id, user_id)
);
CREATE INDEX memberships_by_user ON memberships(user_id, matter_id);

CREATE TABLE documents (
    matter_id uuid REFERENCES matters,
    id uuid DEFAULT gen_random_uuid(),
    name text NOT NULL,
    PRIMARY KEY (matter_id, id)
);
CREATE TABLE document_versions (
    matter_id uuid,
    id uuid DEFAULT gen_random_uuid(),
    document_id uuid NOT NULL,
    version integer NOT NULL CHECK (version > 0),
    kind text NOT NULL CHECK (kind IN ('draft','conformed','executed','tracker','registry')),
    PRIMARY KEY (matter_id, id),
    UNIQUE (matter_id, document_id, version),
    FOREIGN KEY (matter_id, document_id) REFERENCES documents
);
CREATE TABLE findings (
    matter_id uuid REFERENCES matters,
    code text CHECK (code ~ '^DD-([0-9]{2}|[1-9][0-9]{2,})$' AND code <> 'DD-00'),
    summary text NOT NULL,
    version_id uuid,
    evidence_tier evidence_tier NOT NULL,
    verification_status verification_status NOT NULL DEFAULT 'UNVERIFIED',
    PRIMARY KEY (matter_id, code),
    FOREIGN KEY (matter_id, version_id) REFERENCES document_versions
);
CREATE TABLE rfis (
    matter_id uuid REFERENCES matters,
    code text CHECK (code ~ '^RFI-([0-9]{2}|[1-9][0-9]{2,})$' AND code <> 'RFI-00'),
    request text NOT NULL,
    PRIMARY KEY (matter_id, code)
);
CREATE TABLE finding_rfis (
    matter_id uuid,
    finding_code text,
    rfi_code text,
    PRIMARY KEY (matter_id, finding_code, rfi_code),
    FOREIGN KEY (matter_id, finding_code) REFERENCES findings,
    FOREIGN KEY (matter_id, rfi_code) REFERENCES rfis
);
CREATE TABLE approvals (
    matter_id uuid,
    id uuid DEFAULT gen_random_uuid(),
    finding_code text NOT NULL,
    user_id uuid NOT NULL,
    approved boolean NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (matter_id, id),
    FOREIGN KEY (matter_id, finding_code) REFERENCES findings,
    FOREIGN KEY (matter_id, user_id) REFERENCES memberships
);
CREATE TABLE audit_logs (
    matter_id uuid,
    id uuid DEFAULT gen_random_uuid(),
    user_id uuid NOT NULL,
    action text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (matter_id, id),
    FOREIGN KEY (matter_id, user_id) REFERENCES memberships
);
