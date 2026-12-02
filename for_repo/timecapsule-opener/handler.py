"""timecapsule-opener: opens capsules whose time has come.

Trigger: EventBridge Scheduler, every minute (asynchronous invocation).
One UPDATE ... RETURNING opens the due capsules and returns only the rows it changed, so two
runs at the same time never open the same capsule twice. For each opened capsule a row is
added to "notifications". The returned value is the list of opened capsules; it is also the
payload of the Lambda destination (OnSuccess -> SNS topic timecapsule-dev-events).
Settings come from environment variables (DB_HOST, DB_PORT, DB_NAME, DB_USER, DB_PASSWORD).
"""
import datetime
import os
import ssl

import pg8000.dbapi

_conn = None


def _connect():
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


OPEN_SQL = """
UPDATE capsules c
   SET opened_at = %s
  FROM users u
 WHERE u.id = c.user_id AND c.opened_at IS NULL AND c.open_at <= %s
RETURNING c.id, c.user_id, c.title, COALESCE(c.recipient_email, u.email)
"""

NOTIFY_SQL = """
INSERT INTO notifications (capsule_id, user_id, recipient, message, event_id)
VALUES (%s, %s, %s, %s, %s)
ON CONFLICT (event_id) DO NOTHING
"""


def lambda_handler(event, context):
    global _conn
    now = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)
    try:
        if _conn is None:
            _conn = _connect()
        cur = _conn.cursor()
        cur.execute(OPEN_SQL, (now, now))
        rows = cur.fetchall()
        opened = []
        for capsule_id, user_id, title, recipient in rows:
            cur.execute(
                NOTIFY_SQL,
                (capsule_id, user_id, recipient, 'Your capsule "%s" is now open.' % title,
                 "capsule.opened:%d" % capsule_id),
            )
            opened.append({"capsule_id": capsule_id, "user_id": user_id,
                           "title": title, "recipient": recipient})
        _conn.commit()
    except Exception:
        try:
            if _conn is not None:
                _conn.close()
        except Exception:
            pass
        _conn = None
        raise
    print(f"opened {len(opened)} capsule(s)")
    return {"event_type": "capsule.opened", "count": len(opened), "opened": opened}
