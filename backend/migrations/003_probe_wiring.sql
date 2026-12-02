-- Probe cable-wiring reconciliation: cases, same-keystroke controls and the
-- per-batch release decisions produced by src/domain/wiring.py.
CREATE TABLE wiring_cases (
    id uuid PRIMARY KEY,
    name text NOT NULL UNIQUE,
    threshold numeric(6,4) NOT NULL DEFAULT 0.82 CHECK (threshold BETWEEN 0 AND 1),
    tolerance numeric(8,4) NOT NULL DEFAULT 2.0 CHECK (tolerance >= 0),
    status text NOT NULL DEFAULT 'open' CHECK (status IN ('open','decided')),
    report jsonb CHECK (report IS NULL OR jsonb_typeof(report) = 'object'),
    created_by uuid REFERENCES users(id),
    created_at timestamptz NOT NULL DEFAULT now(),
    decided_at timestamptz
);

CREATE TABLE wiring_controls (
    id uuid PRIMARY KEY,
    case_id uuid NOT NULL REFERENCES wiring_cases(id) ON DELETE CASCADE,
    control_id text NOT NULL,
    probe_id text NOT NULL,
    event_id text NOT NULL,
    wave text NOT NULL CHECK (wave IN ('on_time','late')),
    arrived_seq integer NOT NULL DEFAULT 0,
    payload jsonb NOT NULL CHECK (jsonb_typeof(payload) = 'object'),
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (case_id, control_id)
);

CREATE INDEX wiring_controls_case_probe ON wiring_controls (case_id, probe_id, arrived_seq, control_id);

CREATE TABLE wiring_batch_decisions (
    id uuid PRIMARY KEY,
    case_id uuid NOT NULL REFERENCES wiring_cases(id) ON DELETE CASCADE,
    batch_key text NOT NULL,
    batch_name text NOT NULL,
    probe_id text NOT NULL,
    state text NOT NULL CHECK (state IN ('continue_release','resumed','held_ambiguous','held_conflict')),
    reason_code text NOT NULL,
    release_allowed boolean NOT NULL,
    readback jsonb NOT NULL CHECK (jsonb_typeof(readback) = 'object'),
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (case_id, batch_key)
);

CREATE INDEX wiring_batch_decisions_case ON wiring_batch_decisions (case_id, state);
