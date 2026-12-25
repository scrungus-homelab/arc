"""Read the pending accepted candidate while holding a bounded campaign lock."""
import json
import os
import sys
from uuid import UUID

from .storage import connect


def main():
    operation = str(UUID(sys.argv[1]))
    if os.environ.get("ARC_PERSONAL_DISPATCH") != "1":
        raise PermissionError("not an enrolled personal deployment")
    with connect() as db, db.transaction():
        db.execute("SET LOCAL lock_timeout = '5s'")
        db.execute("SET LOCAL idle_in_transaction_session_timeout = '120s'")
        from .storage import lock_owner
        lock_owner(db, operation)
        row = db.execute(
            """SELECT r.publication_request AS packet FROM arc_review r
               JOIN arc_work w USING(operation)
               JOIN arc_campaign c ON w.campaign=c.name
               WHERE r.operation=%s AND r.publishing AND r.result->>'verdict'='passed'
                 AND r.candidate=r.publication_request->>'commit'
                 AND w.state IN ('reserved','dispatching','submitted')
                 AND c.desired='running' AND c.approved IS NOT NULL
                 AND c.approved=(w.spec->>'revision')::bigint
               FOR UPDATE OF c,w,r""",
            (operation,),
        ).fetchone()
        if not row or row["packet"]["policy"] != os.environ["ARC_POLICY_SHA"]:
            raise PermissionError("no live approval")
        print(json.dumps(row["packet"]), flush=True)
        if sys.stdin.readline() != "done\n":
            raise RuntimeError("review interrupted")


if __name__ == "__main__":
    main()
