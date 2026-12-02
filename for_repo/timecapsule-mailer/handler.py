"""timecapsule-mailer: reads capsule.sealed events from SQS and writes a notification row.

Trigger: SQS queue timecapsule-dev-mail (SNS raw delivery, so the body is the event itself).
The function is idempotent: notifications.event_id is UNIQUE and the INSERT uses
ON CONFLICT DO NOTHING, so the same event delivered twice gives one notification.
Settings come from environment variables (DB_HOST, DB_PORT, DB_NAME, DB_USER, DB_PASSWORD).
"""
import json
import os
import ssl

import pg8000.dbapi

_conn = None  # reused between invocations of the same execution environment


def _connect():
    # Same idea as PGSSLMODE=no-verify: the connection is encrypted, the RDS
    # certificate chain is not checked.
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    return pg8000.dbapi.connect(
        host=os.environ["DB_HOST"],
        port=int(os.environ.get("DB_PORT", "5432")),
        database=os.environ["DB_NAME"],
        user=os.environ["DB_USER"],
        password=os.environ["DB_PASSWORD"],
        ssl_context=ctx,
        timeout=10,
    )


def _get_conn():
    global _conn
    if _conn is None:
        _conn = _connect()
    return _conn


INSERT_SQL = """
INSERT INTO notifications (capsule_id, user_id, recipient, message, event_id)
SELECT %s, %s, %s, %s, %s
WHERE EXISTS (SELECT 1 FROM capsules WHERE id = %s)
ON CONFLICT (event_id) DO NOTHING
"""


def handle_event(cur, event):
    if event.get("event_type") != "capsule.sealed":
        print(f"skip: unexpected event_type {event.get('event_type')!r}")
        return
    message = 'Capsule "%s" was sealed for you until %s UTC.' % (event["title"], event["open_at"])
    cur.execute(
        INSERT_SQL,
        (event["capsule_id"], event["user_id"], event["recipient"], message,
         event["event_id"], event["capsule_id"]),
    )
    print(f"event {event['event_id']}: capsule {event['capsule_id']} rows={cur.rowcount}")


def lambda_handler(event, context):
    global _conn
    try:
        conn = _get_conn()
        cur = conn.cursor()
        for record in event["Records"]:
            handle_event(cur, json.loads(record["body"]))
        conn.commit()
    except Exception:
        # Drop the connection so the next try starts clean, then let SQS retry the batch.
        try:
            if _conn is not None:
                _conn.close()
        except Exception:
            pass
        _conn = None
        raise
    return {"processed": len(event["Records"])}
