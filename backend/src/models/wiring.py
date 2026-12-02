"""PostgreSQL access for probe-wiring reconciliation cases."""
from uuid import uuid4

from psycopg.types.json import Jsonb

CASE_SUMMARY = "id, name, threshold, tolerance, status, created_by, created_at, decided_at"


def create_case(conn, name, threshold, tolerance, actor_id):
    return conn.execute(
        f"""INSERT INTO wiring_cases (id, name, threshold, tolerance, created_by)
            VALUES (%s, %s, %s, %s, %s)
            ON CONFLICT (name) DO NOTHING
            RETURNING {CASE_SUMMARY}""",
        (uuid4(), name, threshold, tolerance, actor_id),
    ).fetchone()


def retrieve_case(conn, case_id):
    return conn.execute(f"SELECT {CASE_SUMMARY}, report FROM wiring_cases WHERE id=%s", (case_id,)).fetchone()


def retrieve_by_name(conn, name):
    return conn.execute(f"SELECT {CASE_SUMMARY}, report FROM wiring_cases WHERE name=%s", (name,)).fetchone()


def list_cases(conn, limit, offset):
    return conn.execute(
        f"""SELECT c.{CASE_SUMMARY.replace(', ', ', c.')},
                   (SELECT count(*) FROM wiring_controls k WHERE k.case_id = c.id) AS control_count,
                   (SELECT count(*) FROM wiring_batch_decisions d WHERE d.case_id = c.id) AS decision_count
            FROM wiring_cases c ORDER BY c.created_at DESC, c.id DESC LIMIT %s OFFSET %s""",
        (limit, offset),
    ).fetchall()


def upsert_control(conn, case_id, control):
    """Insert or replace a control record keyed by (case_id, control_id)."""
    row = conn.execute(
        """INSERT INTO wiring_controls
               (id, case_id, control_id, probe_id, event_id, wave, arrived_seq, payload)
           VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
           ON CONFLICT (case_id, control_id) DO UPDATE SET
               probe_id = EXCLUDED.probe_id, event_id = EXCLUDED.event_id, wave = EXCLUDED.wave,
               arrived_seq = EXCLUDED.arrived_seq, payload = EXCLUDED.payload
           RETURNING id, control_id""",
        (uuid4(), case_id, control["control_id"], control["probe_id"], control["event_id"],
         control["wave"], control.get("arrived_seq", 0), Jsonb(control)),
    ).fetchone()
    return row


def list_controls(conn, case_id, limit, offset):
    return conn.execute(
        """SELECT control_id, probe_id, event_id, wave, arrived_seq, payload, created_at
           FROM wiring_controls WHERE case_id=%s
           ORDER BY arrived_seq, control_id LIMIT %s OFFSET %s""",
        (case_id, limit, offset),
    ).fetchall()


def count_controls(conn, case_id):
    return conn.execute("SELECT count(*) AS n FROM wiring_controls WHERE case_id=%s", (case_id,)).fetchone()["n"]


def replace_decisions(conn, case_id, decisions):
    for decision in decisions:
        conn.execute(
            """INSERT INTO wiring_batch_decisions
                   (id, case_id, batch_key, batch_name, probe_id, state, reason_code,
                    release_allowed, readback)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
               ON CONFLICT (case_id, batch_key) DO UPDATE SET
                   batch_name = EXCLUDED.batch_name, probe_id = EXCLUDED.probe_id,
                   state = EXCLUDED.state, reason_code = EXCLUDED.reason_code,
                   release_allowed = EXCLUDED.release_allowed, readback = EXCLUDED.readback,
                   created_at = now()
               RETURNING id""",
            (uuid4(), case_id, decision["batch_id"], decision["batch_name"], decision["probe_id"],
             decision["state"], decision["reason_code"], bool(decision["release_allowed"]),
             Jsonb(decision)),
        )


def save_report(conn, case_id, report):
    conn.execute(
        """UPDATE wiring_cases SET status='decided', report=%s, decided_at=now()
           WHERE id=%s""",
        (Jsonb(report), case_id),
    )


def list_decisions(conn, case_id):
    return conn.execute(
        """SELECT batch_key, batch_name, probe_id, state, reason_code, release_allowed, readback, created_at
           FROM wiring_batch_decisions WHERE case_id=%s
           ORDER BY created_at, batch_key""",
        (case_id,),
    ).fetchall()
