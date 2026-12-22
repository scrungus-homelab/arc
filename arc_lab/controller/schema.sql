CREATE TABLE IF NOT EXISTS arc_version (
    singleton boolean PRIMARY KEY DEFAULT true CHECK (singleton),
    version integer NOT NULL,
    generation bigint NOT NULL DEFAULT 0
);
INSERT INTO arc_version(version) VALUES (1) ON CONFLICT DO NOTHING;

CREATE TABLE IF NOT EXISTS arc_campaign (
    name text PRIMARY KEY,
    repository text UNIQUE NOT NULL,
    original_id text UNIQUE,
    package text NOT NULL,
    mode text NOT NULL CHECK (mode IN ('fixture','subscription')),
    desired text NOT NULL DEFAULT 'paused' CHECK (desired IN ('paused','running','stopped')),
    activity text NOT NULL DEFAULT 'paused',
    config jsonb NOT NULL,
    blockers jsonb NOT NULL DEFAULT '[]',
    revision bigint NOT NULL DEFAULT 1,
    approved bigint,
    budget bigint NOT NULL CHECK (budget >= 0),
    ceiling bigint CHECK (ceiling >= 0),
    spent bigint NOT NULL CHECK (spent >= 0),
    unknowns integer NOT NULL DEFAULT 0 CHECK (unknowns >= 0),
    source_digest text UNIQUE,
    report jsonb NOT NULL DEFAULT '{}',
    last_turn timestamptz,
    updated timestamptz NOT NULL DEFAULT now(),
    CHECK (desired <> 'running' OR approved IS NOT NULL)
);
CREATE TABLE IF NOT EXISTS arc_artifact (
    digest text PRIMARY KEY CHECK (length(digest)=64),
    data bytea NOT NULL
);
CREATE TABLE IF NOT EXISTS arc_source (
    campaign text REFERENCES arc_campaign NOT NULL,
    path text NOT NULL,
    digest text REFERENCES arc_artifact NOT NULL,
    PRIMARY KEY (campaign,path)
);
CREATE TABLE IF NOT EXISTS arc_history (
    campaign text NOT NULL,
    path text NOT NULL,
    relation text NOT NULL,
    ordinal bigint NOT NULL,
    kind text NOT NULL,
    record jsonb NOT NULL,
    PRIMARY KEY (campaign,path,relation,ordinal),
    FOREIGN KEY (campaign,path) REFERENCES arc_source
);
CREATE INDEX IF NOT EXISTS arc_history_kind ON arc_history(campaign,kind);
CREATE TABLE IF NOT EXISTS arc_usage (
    campaign text REFERENCES arc_campaign NOT NULL,
    operation text NOT NULL,
    role text,
    tokens bigint CHECK (tokens >= 0),
    receipt jsonb NOT NULL,
    PRIMARY KEY (campaign,operation)
);
CREATE TABLE IF NOT EXISTS arc_audit (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    request text UNIQUE NOT NULL,
    campaign text REFERENCES arc_campaign NOT NULL,
    action text NOT NULL,
    source text NOT NULL,
    reason text NOT NULL,
    changes jsonb NOT NULL,
    created timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS arc_work (
    operation uuid PRIMARY KEY,
    campaign text REFERENCES arc_campaign NOT NULL,
    generation bigint NOT NULL,
    spec jsonb NOT NULL,
    state text NOT NULL CHECK (state IN ('reserved','dispatching','submitted','unknown','finished','failed')),
    evidence text REFERENCES arc_artifact,
    created timestamptz NOT NULL DEFAULT now(),
    updated timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX IF NOT EXISTS arc_active ON arc_work(campaign)
    WHERE state IN ('reserved','dispatching','submitted','unknown');

-- The reservation survives session loss. Uncertain delivery holds the slot.
CREATE TABLE IF NOT EXISTS arc_turn (
    operation uuid REFERENCES arc_work NOT NULL,
    role text NOT NULL CHECK (role IN ('mastermind','worker')),
    slot text NOT NULL,
    spec jsonb NOT NULL,
    job_uid text,
    state text NOT NULL CHECK (state IN ('dispatching','submitted','unknown','finished','failed')),
    receipt jsonb,
    updated timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY(operation,role),
    CHECK (state <> 'finished' OR (receipt IS NOT NULL AND job_uid IS NOT NULL))
);
CREATE UNIQUE INDEX IF NOT EXISTS arc_profile_writer ON arc_turn(slot)
    WHERE state IN ('dispatching','submitted','unknown');

ALTER TABLE arc_work ADD COLUMN IF NOT EXISTS job_uid text;

ALTER TABLE arc_campaign ADD COLUMN IF NOT EXISTS approval_binding text;
CREATE UNIQUE INDEX IF NOT EXISTS arc_live_writer ON arc_campaign(lower(repository))
    WHERE mode='subscription' AND desired='running';
CREATE TABLE IF NOT EXISTS arc_review (
    operation uuid PRIMARY KEY REFERENCES arc_work,
    request jsonb NOT NULL,
    job_uid text,
    result jsonb,
    candidate text,
    publishing boolean NOT NULL DEFAULT false
);
CREATE UNIQUE INDEX IF NOT EXISTS arc_provider_receipt ON arc_usage ((receipt->>'receipt'))
    WHERE role IN ('mastermind','worker') AND receipt ? 'binding';

-- Optional v1 handoffs. Legacy turns have no workspace rows.
CREATE TABLE IF NOT EXISTS arc_workspace (
    workspace uuid PRIMARY KEY,
    attempt uuid NOT NULL UNIQUE,
    operation uuid NOT NULL REFERENCES arc_work,
    role text NOT NULL CHECK (role IN ('mastermind','worker','grade')),
    parent uuid REFERENCES arc_workspace(attempt),
    manifest text NOT NULL REFERENCES arc_artifact,
    claim_uid uuid UNIQUE,
    output_uid uuid UNIQUE,
    job_uid uuid UNIQUE,
    result text REFERENCES arc_artifact,
    state text NOT NULL CHECK (state IN
        ('allocated','preparing','sealed','consuming','collected','cleaning','removed')),
    UNIQUE(operation,role),
    CHECK ((role='mastermind') = (parent IS NULL)),
    CHECK ((state='allocated') = (claim_uid IS NULL)),
    CHECK ((state='allocated') = (output_uid IS NULL)),
    CHECK (claim_uid <> output_uid),
    CHECK ((state IN ('allocated','preparing','sealed')) = (job_uid IS NULL)),
    CHECK ((state IN ('collected','cleaning','removed')) = (result IS NOT NULL))
);
CREATE TABLE IF NOT EXISTS arc_workspace_event (
    workspace uuid REFERENCES arc_workspace,
    state text NOT NULL,
    recorded timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY(workspace,state)
);
CREATE TABLE IF NOT EXISTS arc_workspace_file (
    workspace uuid REFERENCES arc_workspace,
    path text NOT NULL,
    digest text NOT NULL REFERENCES arc_artifact,
    PRIMARY KEY(workspace,path)
);
