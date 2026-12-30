"""Direct live infrastructure probe for the Compose stack.

Connects to the real PostgreSQL service and counts seeded register rows,
then connects to the real Redis service and performs a write, read back
and delete cycle. Run by the verify container after the HTTP checks so
the live database and cache evidence does not depend on the api layer.

Usage: POSTGRES_HOST=db REDIS_HOST=cache python3 verifier/live_infra_check.py
"""

import os
import sys
import uuid


def check_postgres():
    import pg8000.native

    connection = pg8000.native.Connection(
        user=os.environ.get("POSTGRES_USER", "bridge_audit"),
        password=os.environ.get("POSTGRES_PASSWORD", ""),
        host=os.environ["POSTGRES_HOST"],
        port=int(os.environ.get("POSTGRES_PORT", "5432")),
        database=os.environ.get("POSTGRES_DB", "bridge_audit"),
        timeout=10,
    )
    try:
        counts = {}
        for table in ("bridges_bridge", "bridges_spanchecklist", "bridges_finding"):
            rows = connection.run(f"SELECT count(*) FROM {table}")
            counts[table] = rows[0][0]
        probe = "live-infra-" + uuid.uuid4().hex
        connection.run(
            "INSERT INTO bridges_inspectionevent (kind, summary, bridge_id, actor, created_at) "
            "SELECT 'live_probe', :summary, id, 'verify', now() "
            "FROM bridges_bridge ORDER BY id LIMIT 1",
            summary=probe,
        )
        rows = connection.run(
            "SELECT count(*) FROM bridges_inspectionevent WHERE summary = :summary",
            summary=probe,
        )
        written = rows[0][0]
        connection.run(
            "DELETE FROM bridges_inspectionevent WHERE summary = :summary",
            summary=probe,
        )
    finally:
        connection.close()
    ok = counts["bridges_bridge"] >= 16 and counts["bridges_finding"] >= 72 and written == 1
    print(f"{'ok' if ok else 'FAIL'}: live postgres rows {counts} probe_written={written}")
    return ok


def check_redis():
    import redis

    client = redis.Redis(
        host=os.environ["REDIS_HOST"],
        port=int(os.environ.get("REDIS_PORT", "6379")),
        socket_connect_timeout=5,
        socket_timeout=5,
        decode_responses=True,
    )
    key = "bridge:live-infra:" + uuid.uuid4().hex
    value = uuid.uuid4().hex
    client.set(key, value, ex=60)
    stored = client.get(key)
    deleted = client.delete(key)
    ok = stored == value and deleted == 1
    print(f"{'ok' if ok else 'FAIL'}: live redis write/read/delete stored={stored == value}")
    return ok


def main():
    failures = []
    if not check_postgres():
        failures.append("live postgres rows")
    if not check_redis():
        failures.append("live redis round trip")
    if failures:
        print("live infra check: FAILED", failures)
        return 1
    print("live infra check: OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
