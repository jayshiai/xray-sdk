-- Drop existing tables and recreate
DROP TABLE IF EXISTS decisions CASCADE;
DROP TABLE IF EXISTS steps CASCADE;
DROP TABLE IF EXISTS runs CASCADE;
DROP MATERIALIZED VIEW IF EXISTS decision_summary CASCADE;

CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

CREATE TABLE runs (
    run_id VARCHAR(255) PRIMARY KEY,
    name VARCHAR(255) NOT NULL,
    metadata JSONB DEFAULT '{}',
    started_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
    ended_at TIMESTAMP WITH TIME ZONE
);

CREATE INDEX idx_runs_name ON runs(name);
CREATE INDEX idx_runs_started_at ON runs(started_at DESC);

CREATE TABLE steps (
    step_id VARCHAR(255) PRIMARY KEY,
    run_id VARCHAR(255) NOT NULL,
    parent_step_id VARCHAR(255),  -- Logical reference, no FK constraint
    depth INTEGER NOT NULL DEFAULT 0,
    name VARCHAR(255) NOT NULL,
    input JSONB,
    output JSONB,
    metadata JSONB DEFAULT '{}',
    started_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
    ended_at TIMESTAMP WITH TIME ZONE,
    CONSTRAINT steps_run_id_fkey FOREIGN KEY (run_id) REFERENCES runs(run_id) ON DELETE CASCADE DEFERRABLE INITIALLY DEFERRED
);

CREATE INDEX idx_steps_run_id ON steps(run_id);
CREATE INDEX idx_steps_parent_step_id ON steps(parent_step_id);
CREATE INDEX idx_steps_name ON steps(name);
CREATE INDEX idx_steps_started_at ON steps(started_at DESC);

CREATE INDEX idx_steps_metadata ON steps USING GIN(metadata);
CREATE INDEX idx_steps_input ON steps USING GIN(input);
CREATE INDEX idx_steps_output ON steps USING GIN(output);

CREATE TABLE decisions (
    decision_id VARCHAR(255) PRIMARY KEY,
    step_id VARCHAR(255) NOT NULL,
    candidate_id VARCHAR(255) NOT NULL,
    status VARCHAR(50) NOT NULL CHECK (status IN ('accepted', 'rejected')),
    reason TEXT,
    score DECIMAL(10, 6),
    metadata JSONB DEFAULT '{}',
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    CONSTRAINT decisions_step_id_fkey FOREIGN KEY (step_id) REFERENCES steps(step_id) ON DELETE CASCADE DEFERRABLE INITIALLY DEFERRED
);

CREATE INDEX idx_decisions_step_id ON decisions(step_id);
CREATE INDEX idx_decisions_status ON decisions(status);
CREATE INDEX idx_decisions_candidate_id ON decisions(candidate_id);
CREATE INDEX idx_decisions_score ON decisions(score DESC);

CREATE MATERIALIZED VIEW decision_summary AS
SELECT
    step_id,
    COUNT(*) as total_decisions,
    COUNT(*) FILTER (WHERE status = 'accepted') as accepted_count,
    COUNT(*) FILTER (WHERE status = 'rejected') as rejected_count,
    ROUND(
        COUNT(*) FILTER (WHERE status = 'rejected')::numeric /
        NULLIF(COUNT(*), 0),
        4
    ) as rejection_rate
FROM decisions
GROUP BY step_id;

CREATE UNIQUE INDEX idx_decision_summary_step_id ON decision_summary(step_id);

CREATE INDEX idx_decision_summary_rejection_rate ON decision_summary(rejection_rate);

CREATE OR REPLACE FUNCTION refresh_decision_summary()
RETURNS void AS $$
BEGIN
    REFRESH MATERIALIZED VIEW CONCURRENTLY decision_summary;
END;
$$ LANGUAGE plpgsql;