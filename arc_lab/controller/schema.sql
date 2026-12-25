CREATE TABLE IF NOT EXISTS arc_version (
    singleton boolean PRIMARY KEY DEFAULT true CHECK (singleton),
    version integer NOT NULL,
    generation bigint NOT NULL DEFAULT 0
);
INSERT INTO arc_version(version) VALUES (1) ON CONFLICT DO NOTHING;

CREATE TABLE IF NOT EXISTS arc_campaign (
    name text PRIMARY KEY,
    repository text NOT NULL,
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
ALTER TABLE arc_campaign ADD COLUMN IF NOT EXISTS github_project jsonb;
ALTER TABLE arc_campaign ADD COLUMN IF NOT EXISTS evaluator_grant jsonb;
DROP INDEX IF EXISTS arc_github_project_id;
CREATE UNIQUE INDEX IF NOT EXISTS arc_personal_writer ON arc_campaign ((github_project->>'id'))
    WHERE github_project IS NOT NULL AND desired='running';
-- Imported unknowns stay visible. A reviewed historical exception cannot
-- apply to a later charge, which increments unknowns independently.
ALTER TABLE arc_campaign ADD COLUMN IF NOT EXISTS waived_unknowns integer
    NOT NULL DEFAULT 0 CHECK (waived_unknowns >= 0 AND waived_unknowns <= unknowns);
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
ALTER TABLE arc_work ADD COLUMN IF NOT EXISTS evaluating boolean NOT NULL DEFAULT false;
-- Legacy operations keep exclusive admission until they drain.
ALTER TABLE arc_work ADD COLUMN IF NOT EXISTS lane text NOT NULL DEFAULT 'fixture';
ALTER TABLE arc_work ALTER COLUMN lane SET DEFAULT 'fixture';
ALTER TABLE arc_work ADD COLUMN IF NOT EXISTS reserved_tokens bigint NOT NULL DEFAULT 0 CHECK(reserved_tokens>=0);
ALTER TABLE arc_work ADD COLUMN IF NOT EXISTS cancel_reason text;
CREATE UNIQUE INDEX IF NOT EXISTS arc_planner_writer ON arc_work(campaign)
    WHERE lane IN ('fixture','mastermind') AND NOT evaluating AND state IN ('reserved','dispatching','submitted','unknown');
CREATE UNIQUE INDEX IF NOT EXISTS arc_analist_lane ON arc_work(campaign)
    WHERE lane='analist' AND state IN ('reserved','dispatching','submitted','unknown');
DROP INDEX IF EXISTS arc_planning_lane;
DROP INDEX IF EXISTS arc_director_lane;
DROP INDEX IF EXISTS arc_active;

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
ALTER TABLE arc_review ADD COLUMN IF NOT EXISTS publication_request jsonb;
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

-- Append-only research records. Only queue projections and cursors change.
CREATE TABLE IF NOT EXISTS arc_node (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    campaign text NOT NULL REFERENCES arc_campaign,
    operation uuid REFERENCES arc_work,
    kind text NOT NULL, title text NOT NULL, body text NOT NULL,
    status text NOT NULL, confidence text NOT NULL, author text NOT NULL,
    evidence text REFERENCES arc_artifact,
    metadata jsonb NOT NULL DEFAULT '{}',
    created timestamptz NOT NULL DEFAULT clock_timestamp(),
    UNIQUE (campaign,id),
    CHECK (confidence NOT IN ('verified','measured') OR
           (author='evaluator' AND evidence IS NOT NULL AND operation IS NOT NULL))
);
CREATE INDEX IF NOT EXISTS arc_recent ON arc_node(campaign,kind,id DESC);
CREATE INDEX IF NOT EXISTS arc_operation_nodes ON arc_node(operation);
CREATE INDEX IF NOT EXISTS arc_search ON arc_node USING gin
    (to_tsvector('simple',title || ' ' || body));
CREATE TABLE IF NOT EXISTS arc_edge (
    campaign text NOT NULL,
    source bigint NOT NULL, target bigint NOT NULL, relation text NOT NULL,
    PRIMARY KEY (campaign,source,target,relation),
    FOREIGN KEY (campaign,source) REFERENCES arc_node(campaign,id),
    FOREIGN KEY (campaign,target) REFERENCES arc_node(campaign,id),
    CHECK (source <> target)
);
CREATE INDEX IF NOT EXISTS arc_reverse ON arc_edge(campaign,target);
CREATE TABLE IF NOT EXISTS arc_frontier (
    campaign text NOT NULL, id bigint PRIMARY KEY,
    status text NOT NULL CHECK(status IN ('queued','active','paused','completed','exhausted','failed')),
    priority integer NOT NULL, reason text NOT NULL, fingerprint text NOT NULL,
    operation uuid UNIQUE REFERENCES arc_work,
    FOREIGN KEY (campaign,id) REFERENCES arc_node(campaign,id),
    UNIQUE (campaign,fingerprint)
);
CREATE INDEX IF NOT EXISTS arc_queue ON arc_frontier(campaign,status,priority DESC,id);
CREATE TABLE IF NOT EXISTS arc_cursor (
    campaign text PRIMARY KEY REFERENCES arc_campaign,
    seen bigint NOT NULL DEFAULT 0,
    approval bigint NOT NULL
);

CREATE TABLE IF NOT EXISTS arc_digest (
    campaign text REFERENCES arc_campaign NOT NULL,
    through bigint NOT NULL, content jsonb NOT NULL,
    PRIMARY KEY(campaign,through)
);
CREATE TABLE IF NOT EXISTS arc_compute (
    operation uuid REFERENCES arc_work NOT NULL, role text NOT NULL,
    cpu_ns bigint CHECK(cpu_ns>=0), wall_ms bigint CHECK(wall_ms>=0),
    PRIMARY KEY(operation,role)
);
CREATE INDEX IF NOT EXISTS arc_synthetic_usage ON arc_usage(campaign)
    WHERE receipt->>'synthetic'='true';

-- Retention applies to copies on claims. Durable evidence is never deleted here.
CREATE OR REPLACE VIEW arc_workspace_inventory AS
 SELECT w.campaign,s.operation,s.attempt,s.workspace,s.role,s.state,f.digest,
        octet_length(a.data) AS bytes,split_part(f.path,'/',1) AS category,
        'evidence'::text AS retention
 FROM arc_workspace_file f JOIN arc_artifact a USING(digest)
 JOIN arc_workspace s USING(workspace) JOIN arc_work w USING(operation)
 UNION ALL
 SELECT w.campaign,s.operation,s.attempt,s.workspace,s.role,s.state,a.digest,
        octet_length(a.data),CASE WHEN a.digest=s.result THEN 'result' ELSE 'manifest' END,
        'evidence'::text
 FROM arc_workspace s JOIN arc_work w USING(operation)
 JOIN arc_artifact a ON a.digest IN (s.manifest,s.result);

CREATE TABLE IF NOT EXISTS arc_gpu_event (
    operation uuid NOT NULL REFERENCES arc_work,
    phase text NOT NULL,
    job_uid text,
    reason text,
    observed timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (operation,phase)
);

CREATE TABLE IF NOT EXISTS arc_upstream (
    campaign text PRIMARY KEY REFERENCES arc_campaign,
    observed text NOT NULL,
    reviewed text,
    integrated text NOT NULL,
    research text NOT NULL,
    package_changed boolean NOT NULL,
    action text,
    updated timestamptz NOT NULL DEFAULT now()
);

ALTER TABLE arc_frontier ADD COLUMN IF NOT EXISTS revision bigint NOT NULL DEFAULT 1;

CREATE TABLE IF NOT EXISTS arc_refresh (
    request uuid PRIMARY KEY,
    observed timestamptz NOT NULL,
    source text NOT NULL,
    job jsonb NOT NULL,
    uid text,
    status text NOT NULL,
    updated timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX IF NOT EXISTS arc_refresh_active ON arc_refresh ((true))
    WHERE status IN ('queued','submitted');

-- Part zero preserves the original one-workspace-per-role protocol.
ALTER TABLE arc_workspace ADD COLUMN IF NOT EXISTS part integer NOT NULL DEFAULT 0
  CHECK (part BETWEEN 0 AND 16 AND (part=0 OR role='grade'));
CREATE UNIQUE INDEX IF NOT EXISTS arc_workspace_part ON arc_workspace(operation,role,part);
ALTER TABLE arc_workspace DROP CONSTRAINT IF EXISTS arc_workspace_operation_role_key;
ALTER TABLE arc_gpu_event ADD COLUMN IF NOT EXISTS part integer NOT NULL DEFAULT 0;
DO $$
BEGIN
  IF EXISTS (SELECT FROM pg_constraint WHERE conrelid='arc_gpu_event'::regclass
             AND conname='arc_gpu_event_pkey' AND cardinality(conkey)=2) THEN
    ALTER TABLE arc_gpu_event DROP CONSTRAINT arc_gpu_event_pkey,
        ADD PRIMARY KEY(operation,part,phase);
  END IF;
END $$;

-- Keep the historical request separate from the account's reported model.
-- These columns avoid reading large Job payloads on dashboard requests.
ALTER TABLE arc_turn ADD COLUMN IF NOT EXISTS requested_model text;
ALTER TABLE arc_turn ADD COLUMN IF NOT EXISTS effort text;
ALTER TABLE arc_turn ADD COLUMN IF NOT EXISTS investigation bigint;
UPDATE arc_turn t SET requested_model=w.spec#>>'{live,model}',
    effort=w.spec#>>'{live,effort}',
    investigation=CASE WHEN t.role='worker' THEN (w.spec#>>'{plan,id}')::bigint END
FROM arc_work w WHERE t.operation=w.operation AND t.slot IN ('subscription','subscription:2')
    AND t.requested_model IS NULL AND w.spec ? 'live';

CREATE OR REPLACE VIEW arc_invocation AS
SELECT w.campaign,t.operation,CASE WHEN t.role='worker' AND w.spec->>'methodology'='analist'
    THEN 'analist' ELSE t.role END AS role,t.investigation,t.requested_model,t.effort,
    t.state,t.updated,u.tokens,
    t.receipt->'input_tokens' AS input_tokens,t.receipt->'output_tokens' AS output_tokens,
    t.receipt->'cached_input_tokens' AS cached_input_tokens,
    t.receipt->'reasoning_output_tokens' AS reasoning_output_tokens,
    t.receipt->>'provider_status' AS provider_status,
    t.receipt->'telemetry' AS telemetry
FROM arc_turn t JOIN arc_work w USING(operation)
LEFT JOIN arc_usage u ON u.campaign=w.campaign AND u.operation=t.operation::text||':'||t.role
WHERE t.slot IN ('subscription','subscription:2');

CREATE TABLE IF NOT EXISTS arc_catalog (
    singleton boolean PRIMARY KEY DEFAULT true CHECK (singleton),
    image text NOT NULL,
    operation uuid NOT NULL,
    uid text,
    models text[],
    updated timestamptz NOT NULL DEFAULT now()
);

-- A capability is minted once, when the immutable agent input is sealed.
CREATE TABLE IF NOT EXISTS arc_mcp_turn (
    attempt uuid PRIMARY KEY REFERENCES arc_workspace(attempt),
    token_hash text UNIQUE NOT NULL,
    expires timestamptz NOT NULL,
    calls integer NOT NULL DEFAULT 0,
    bytes bigint NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS arc_mcp_write (
    attempt uuid REFERENCES arc_mcp_turn,
    request_id text NOT NULL,
    fingerprint text NOT NULL,
    outcome jsonb NOT NULL,
    pending jsonb,
    PRIMARY KEY(attempt,request_id)
);
CREATE TABLE IF NOT EXISTS arc_worker_output (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    campaign text NOT NULL REFERENCES arc_campaign,
    attempt uuid NOT NULL REFERENCES arc_mcp_turn,
    report bigint,
    investigation bigint NOT NULL,
    name text NOT NULL,
    size integer NOT NULL CHECK(size BETWEEN 0 AND 4194304),
    digest text NOT NULL REFERENCES arc_artifact,
    UNIQUE(attempt,name),
    FOREIGN KEY(campaign,report) REFERENCES arc_node(campaign,id),
    FOREIGN KEY(campaign,investigation) REFERENCES arc_node(campaign,id)
);
CREATE INDEX IF NOT EXISTS arc_worker_files ON arc_worker_output(campaign,report,id);
CREATE TABLE IF NOT EXISTS arc_mcp_call (
    attempt uuid REFERENCES arc_mcp_turn,
    ordinal integer NOT NULL,
    tool text NOT NULL,
    failed boolean NOT NULL,
    bytes integer NOT NULL,
    PRIMARY KEY(attempt,ordinal)
);

ALTER TABLE arc_worker_output ADD COLUMN IF NOT EXISTS media_type text NOT NULL DEFAULT 'application/octet-stream';
ALTER TABLE arc_mcp_call ADD COLUMN IF NOT EXISTS request_hash text;
ALTER TABLE arc_mcp_call ADD COLUMN IF NOT EXISTS reference_ids bigint[] NOT NULL DEFAULT '{}';

-- Opt-in adaptive measurements use a mounted grade workspace but no primary review.
CREATE TABLE IF NOT EXISTS arc_method (
    campaign text NOT NULL, id bigint PRIMARY KEY, digest text NOT NULL,
    tier text NOT NULL DEFAULT 'experimental' CHECK(tier IN ('experimental','validated','suspended')),
    revision bigint NOT NULL DEFAULT 0,
    UNIQUE(campaign,digest), UNIQUE(campaign,id),
    FOREIGN KEY(campaign,id) REFERENCES arc_node(campaign,id)
);
CREATE TABLE IF NOT EXISTS arc_measurement (
    operation uuid PRIMARY KEY REFERENCES arc_work,
    campaign text NOT NULL, approval bigint NOT NULL, investigation bigint NOT NULL,
    method bigint NOT NULL, implementation bigint NOT NULL, proposal bigint NOT NULL,
    request jsonb, job_uid text, result bigint,
    UNIQUE(campaign,investigation),
    FOREIGN KEY(campaign,investigation) REFERENCES arc_node(campaign,id),
    FOREIGN KEY(campaign,implementation) REFERENCES arc_node(campaign,id),
    FOREIGN KEY(campaign,proposal) REFERENCES arc_node(campaign,id),
    FOREIGN KEY(campaign,method) REFERENCES arc_method(campaign,id),
    FOREIGN KEY(campaign,result) REFERENCES arc_node(campaign,id)
);
CREATE TABLE IF NOT EXISTS arc_method_decision (
    campaign text NOT NULL, id bigint PRIMARY KEY, method bigint NOT NULL,
    revision bigint NOT NULL, action text NOT NULL CHECK(action IN ('promote','demote')),
    binding text NOT NULL, measurement bigint NOT NULL,
    status text NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','disputed','applied','stale')),
    UNIQUE(campaign,id),
    FOREIGN KEY(campaign,id) REFERENCES arc_node(campaign,id),
    FOREIGN KEY(campaign,method) REFERENCES arc_method(campaign,id),
    FOREIGN KEY(campaign,measurement) REFERENCES arc_node(campaign,id)
);
CREATE TABLE IF NOT EXISTS arc_method_vote (
    campaign text NOT NULL, proposal bigint NOT NULL, report bigint NOT NULL,
    voter text NOT NULL CHECK(voter IN ('analist','mastermind')),
    decision text NOT NULL CHECK(decision IN ('approve','reject')), reason text NOT NULL,
    PRIMARY KEY(proposal,voter),
    FOREIGN KEY(campaign,proposal) REFERENCES arc_method_decision(campaign,id),
    FOREIGN KEY(campaign,report) REFERENCES arc_node(campaign,id)
);
CREATE TABLE IF NOT EXISTS arc_method_task (
    campaign text NOT NULL, investigation bigint PRIMARY KEY,
    approval bigint NOT NULL, purpose text NOT NULL CHECK(purpose IN ('analist','replication')),
    FOREIGN KEY(campaign,investigation) REFERENCES arc_node(campaign,id)
);

-- Knowledge belongs to a campaign. The exploration node is a stable citation,
-- never the source of the current status or text.
CREATE TABLE IF NOT EXISTS arc_claim (
    campaign text NOT NULL, id bigint PRIMARY KEY,
    revision integer NOT NULL DEFAULT 0, pending jsonb, challenge jsonb,
    UNIQUE(campaign,id),
    FOREIGN KEY(campaign,id) REFERENCES arc_node(campaign,id)
);
CREATE TABLE IF NOT EXISTS arc_claim_revision (
    campaign text NOT NULL, id bigint NOT NULL, revision integer NOT NULL,
    data jsonb NOT NULL, created timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY(campaign,id,revision),
    FOREIGN KEY(campaign,id) REFERENCES arc_claim(campaign,id)
);
CREATE INDEX IF NOT EXISTS arc_claim_search ON arc_claim_revision USING gin
    (to_tsvector('simple', (data->>'subject') || ' ' || (data->>'claim')));
CREATE INDEX IF NOT EXISTS arc_claim_dependencies ON arc_claim_revision USING gin ((data->'dependencies'));
CREATE TABLE IF NOT EXISTS arc_claim_event (
    seq bigserial PRIMARY KEY, campaign text NOT NULL, id bigint NOT NULL,
    revision integer NOT NULL, author text NOT NULL, report bigint, action text NOT NULL,
    details jsonb NOT NULL, created timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY(campaign,id) REFERENCES arc_claim(campaign,id),
    FOREIGN KEY(campaign,report) REFERENCES arc_node(campaign,id)
);
CREATE INDEX IF NOT EXISTS arc_claim_history ON arc_claim_event(campaign,id,seq);
CREATE TABLE IF NOT EXISTS arc_observation (
    id bigserial PRIMARY KEY, campaign text NOT NULL, source bigint NOT NULL,
    investigation bigint, operation uuid NOT NULL REFERENCES arc_work, step integer NOT NULL,
    event text NOT NULL, summary text NOT NULL, base text NOT NULL, digest text NOT NULL,
    created timestamptz NOT NULL DEFAULT now(), UNIQUE(campaign,source,step),
    FOREIGN KEY(campaign,source) REFERENCES arc_node(campaign,id),
    FOREIGN KEY(campaign,investigation) REFERENCES arc_node(campaign,id)
);
CREATE INDEX IF NOT EXISTS arc_observation_page ON arc_observation(campaign,id DESC);
CREATE INDEX IF NOT EXISTS arc_claim_evidence ON arc_claim_revision USING gin ((data->'evidence_ids'));

CREATE TABLE IF NOT EXISTS arc_knowledge_import (
    campaign text REFERENCES arc_campaign NOT NULL,
    source text NOT NULL CHECK (source IN ('history','repository')),
    digest text NOT NULL,
    receipt jsonb NOT NULL,
    created timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY(campaign,source)
);

-- A paused personal campaign holds no writer lease. Keep arc_live_writer.
ALTER TABLE arc_campaign DROP CONSTRAINT IF EXISTS arc_campaign_repository_key;
CREATE UNIQUE INDEX IF NOT EXISTS arc_fixed_repository ON arc_campaign(repository)
    WHERE github_project IS NULL;
ALTER TABLE arc_work ADD COLUMN IF NOT EXISTS retry_at timestamptz;
ALTER TABLE arc_work ADD COLUMN IF NOT EXISTS retries integer NOT NULL DEFAULT 0;
ALTER TABLE arc_campaign ADD COLUMN IF NOT EXISTS retry_at timestamptz;
ALTER TABLE arc_campaign ADD COLUMN IF NOT EXISTS failures integer NOT NULL DEFAULT 0;

ALTER TABLE arc_cursor ADD COLUMN IF NOT EXISTS concluded boolean NOT NULL DEFAULT false;
ALTER TABLE arc_cursor ADD COLUMN IF NOT EXISTS prefer_worker boolean NOT NULL DEFAULT false;
ALTER TABLE arc_frontier ADD COLUMN IF NOT EXISTS cancellation text;
CREATE INDEX IF NOT EXISTS arc_work_open ON arc_work(campaign,lane) WHERE state NOT IN ('finished','failed');
-- Chat admission and delivery are independent of research reservations and cursors.
CREATE TABLE IF NOT EXISTS arc_chat (
    id uuid PRIMARY KEY,
    audience text NOT NULL,
    campaign text REFERENCES arc_campaign,
    repository text NOT NULL,
    project jsonb,
    binding text NOT NULL,
    revision text NOT NULL,
    created timestamptz NOT NULL DEFAULT now(),
    UNIQUE(audience,campaign)
);
CREATE TABLE IF NOT EXISTS arc_message (
    ordinal bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    request uuid NOT NULL UNIQUE,
    thread uuid NOT NULL REFERENCES arc_chat,
    kind text NOT NULL CHECK (kind IN ('question','objective','evaluator')),
    body text NOT NULL,
    objective text NOT NULL,
    selected bigint,
    parent uuid REFERENCES arc_message(request),
    guidance bigint,
    state text NOT NULL CHECK(state IN ('waiting','starting','running','answered','failed','unknown')),
    answer text,
    sources jsonb NOT NULL DEFAULT '[]',
    receipt jsonb,
    review text CHECK(review IN ('accepted','rejected')),
    created timestamptz NOT NULL DEFAULT clock_timestamp(),
    updated timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE INDEX IF NOT EXISTS arc_chat_history ON arc_message(thread,ordinal);
CREATE UNIQUE INDEX IF NOT EXISTS arc_chat_pending ON arc_message(thread)
    WHERE state IN ('waiting','starting','running');
-- An unresolved receipt retains its reservation but owns no execution slot.
CREATE UNIQUE INDEX IF NOT EXISTS arc_chat_active ON arc_message((true))
    WHERE state IN ('starting','running');
DROP INDEX IF EXISTS arc_chat_dispatch;
ALTER TABLE arc_message ADD COLUMN IF NOT EXISTS transport jsonb;
ALTER TABLE arc_message ADD COLUMN IF NOT EXISTS delivery jsonb;
-- Independent append-only observations, never an execution or accounting authority.
CREATE TABLE IF NOT EXISTS arc_chat_read (
    event uuid PRIMARY KEY,
    request uuid NOT NULL REFERENCES arc_message(request) ON DELETE CASCADE,
    source jsonb,
    recorded timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE INDEX IF NOT EXISTS arc_chat_reads ON arc_chat_read(request,recorded);
ALTER TABLE arc_message ADD COLUMN IF NOT EXISTS stop_reason text;
ALTER TABLE arc_message ADD COLUMN IF NOT EXISTS observed_tokens bigint NOT NULL DEFAULT 0;
ALTER TABLE arc_message ADD COLUMN IF NOT EXISTS progress_at timestamptz;
ALTER TABLE arc_campaign ADD COLUMN IF NOT EXISTS chat_reserved bigint NOT NULL DEFAULT 0 CHECK(chat_reserved >= 0);
ALTER TABLE arc_chat ADD COLUMN IF NOT EXISTS budget bigint NOT NULL DEFAULT 0;
ALTER TABLE arc_message ADD COLUMN IF NOT EXISTS reserved bigint NOT NULL DEFAULT 0;
ALTER TABLE arc_message ADD COLUMN IF NOT EXISTS tokens bigint;
ALTER TABLE arc_message ADD COLUMN IF NOT EXISTS tool_hash text;
ALTER TABLE arc_message ADD COLUMN IF NOT EXISTS tool_calls int NOT NULL DEFAULT 0;
CREATE UNIQUE INDEX IF NOT EXISTS arc_chat_token ON arc_message(tool_hash) WHERE state='running';

-- 0012. Keep desired as the writer lease, including for older schedulers.
ALTER TABLE arc_campaign ADD COLUMN IF NOT EXISTS run_intent text
    CHECK (run_intent IN ('running','paused','stopped'));
ALTER TABLE arc_campaign ADD COLUMN IF NOT EXISTS intent_epoch bigint NOT NULL DEFAULT 0;
UPDATE arc_campaign SET run_intent=CASE WHEN desired='paused' AND activity='queued'
    AND approved IS NOT NULL THEN 'running' ELSE desired END WHERE run_intent IS NULL;
ALTER TABLE arc_campaign ALTER COLUMN run_intent SET DEFAULT 'paused';
ALTER TABLE arc_review ADD COLUMN IF NOT EXISTS publish_attempted boolean NOT NULL DEFAULT false;
CREATE TABLE IF NOT EXISTS arc_incident (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    campaign text NOT NULL REFERENCES arc_campaign,
    epoch bigint NOT NULL,
    cause text NOT NULL,
    operation uuid REFERENCES arc_work,
    responsible text NOT NULL CHECK (responsible IN ('arc','owner','admin')),
    opened timestamptz NOT NULL DEFAULT now(),
    checked timestamptz NOT NULL DEFAULT now(),
    attempts integer NOT NULL DEFAULT 0,
    next_check timestamptz,
    escalated timestamptz,
    resolved timestamptz,
    resolution text
);
CREATE UNIQUE INDEX IF NOT EXISTS arc_incident_open
    ON arc_incident(campaign,cause,coalesce(operation::text,'')) WHERE resolved IS NULL;
CREATE TABLE IF NOT EXISTS arc_alert (
    incident bigint NOT NULL REFERENCES arc_incident,
    transition text NOT NULL,
    recipient text NOT NULL,
    status text NOT NULL DEFAULT 'pending',
    attempts integer NOT NULL DEFAULT 0,
    due timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY(incident,transition,recipient)
);

ALTER TABLE arc_alert ADD COLUMN IF NOT EXISTS batch uuid;
ALTER TABLE arc_campaign ADD COLUMN IF NOT EXISTS recovery_checked timestamptz;
ALTER TABLE arc_work ADD COLUMN IF NOT EXISTS submitted_since timestamptz;
ALTER TABLE arc_campaign ADD COLUMN IF NOT EXISTS run_subject text;
ALTER TABLE arc_campaign ADD COLUMN IF NOT EXISTS identity_hold boolean NOT NULL DEFAULT false;

ALTER TABLE arc_campaign ADD COLUMN IF NOT EXISTS discovery_status text;
ALTER TABLE arc_knowledge_import ADD COLUMN IF NOT EXISTS review_revision bigint;
CREATE TABLE IF NOT EXISTS arc_secret (
    id uuid PRIMARY KEY, name text UNIQUE NOT NULL, version bigint NOT NULL,
    sealed bytea NOT NULL, changed timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS arc_secret_grant (
    campaign text REFERENCES arc_campaign(name) ON DELETE CASCADE,
    secret uuid REFERENCES arc_secret(id) ON DELETE RESTRICT,
    PRIMARY KEY(campaign, secret)
);
CREATE TABLE IF NOT EXISTS arc_secret_event (
    occurred timestamptz DEFAULT now(), actor text NOT NULL, action text NOT NULL,
    secret uuid NOT NULL, version bigint NOT NULL
);
ALTER TABLE arc_campaign ADD COLUMN IF NOT EXISTS external_hosts jsonb NOT NULL DEFAULT '[]';

-- A pointer change creates a new epoch, even when returning to an older build.
CREATE TABLE IF NOT EXISTS arc_environment (
    campaign text NOT NULL REFERENCES arc_campaign(name),
    build uuid NOT NULL,
    parent_epoch bigint NOT NULL CHECK (parent_epoch >= 0),
    recipe text NOT NULL CHECK (recipe ~ '^[a-f0-9]{64}$'),
    state text NOT NULL CHECK (state IN ('requested','resolving','building','verifying','ready','failed')),
    result jsonb,
    failure text,
    created timestamptz NOT NULL DEFAULT now(),
    updated timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY(campaign,build),
    CHECK ((state='ready')=(result IS NOT NULL)),
    CHECK ((state='failed')=(failure IS NOT NULL))
);
CREATE UNIQUE INDEX IF NOT EXISTS arc_environment_unique ON arc_environment(campaign,parent_epoch,recipe)
    WHERE state <> 'failed';
CREATE TABLE IF NOT EXISTS arc_environment_request (
    campaign text NOT NULL,
    request uuid NOT NULL,
    build uuid NOT NULL,
    PRIMARY KEY(campaign,request),
    FOREIGN KEY(campaign,build) REFERENCES arc_environment(campaign,build)
);
CREATE TABLE IF NOT EXISTS arc_environment_activation (
    campaign text NOT NULL,
    epoch bigint NOT NULL CHECK(epoch>0),
    build uuid NOT NULL,
    created timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY(campaign,epoch),
    FOREIGN KEY(campaign,build) REFERENCES arc_environment(campaign,build)
);
