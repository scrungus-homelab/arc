"""Offline import. Run only on drained controllers with the reviewed policy snapshot."""

import hashlib
import json
import re

from psycopg.types.json import Jsonb

from arc_lab.controller.repository import _scope

# Explicitly classify every input. The ledger remains authoritative for spend and budget.
PARAMETERS = {
    "criteria",
    "effort",
    "worker_effort",
    "guidance",
    "timeout",
    "resources",
    "promotion_criteria",
    "evolution",
    "seed_batches",
    "knowledge",
    "reserve",
    "workspace_seconds",
    "workspace_bytes",
}
BINDINGS = {"repository", "package", "base", "evaluator", "paths"}
RETIRED = {"overlap_evaluation", "budget", "turns", "transport", "objective", "model"}


def convert(row, policy, project):
    project = dict(project)
    for key in ("id", "owner", "installation"):
        project[key] = str(project[key])
    if set(policy) - PARAMETERS - BINDINGS - RETIRED:
        raise ValueError("unclassified policy setting")
    if (policy.get("transport") != "mounted-v1"
            or row["package"] != policy["package"]
            or row["repository"] != policy["repository"]
            or project["repository"] != row["repository"]
            or not all(re.fullmatch(r"[1-9][0-9]{0,18}", project[k]) for k in ("id", "owner", "installation"))
            or not all(re.fullmatch(r"[a-f0-9]{40}", policy[k]) for k in ("base", "package"))
            or not re.fullmatch(r"registry\.lab/arc/evaluator@sha256:[0-9a-f]{64}", policy["evaluator"])):
        raise ValueError("resolve repository and evaluator bindings before import")
    _scope(policy["paths"])
    for key in ("objective", "model"):
        if key in row["config"] and row["config"][key] != policy[key]:
            raise ValueError("review configuration mismatch before import")
    # Never fill an unconfigured objective or implicitly accept a draft.
    binding = {k: project[k] for k in ("id", "owner", "installation", "repository")}
    binding["head"] = row["package"]
    grant = {k: policy[k] for k in PARAMETERS | BINDINGS if k in policy}
    from arc_lab.controller.knowledge import standard

    grant["knowledge"] = standard(grant)["knowledge"]
    grant["repository_id"] = project["id"]
    return binding, grant


def migrate(db, raw, expected_digest, projects, *, apply=False):
    if hashlib.sha256(raw).hexdigest() != expected_digest:
        raise ValueError("policy digest mismatch")
    policies = json.loads(raw)
    with db.transaction(force_rollback=not apply):
        db.execute("SET LOCAL lock_timeout='5s'")
        db.execute("LOCK TABLE arc_campaign, arc_work, arc_chat, arc_message IN ACCESS EXCLUSIVE MODE")
        if db.execute("""SELECT 1 FROM arc_work WHERE state NOT IN ('finished','failed')
            UNION ALL SELECT 1 FROM arc_message WHERE state IN ('waiting','starting','running','unknown')
            UNION ALL SELECT 1 FROM arc_campaign WHERE desired='running' OR run_intent='running'
            OR chat_reserved>0 LIMIT 1""").fetchone():
            raise ValueError("drain outstanding work before importing")
        db.execute("ALTER TABLE arc_campaign ADD COLUMN IF NOT EXISTS evaluator_grant jsonb")
        rows = db.execute("SELECT * FROM arc_campaign WHERE mode='subscription'").fetchall()
        if set(policies) - {r["name"] for r in rows}:
            raise ValueError("policy has no corresponding campaign")
        count = 0
        for row in rows:
            name = row["name"]
            if name not in policies:
                if not row["github_project"] or row["evaluator_grant"] is not None:
                    raise ValueError("missing reviewed binding")
                continue
            project, grant = convert(row, policies[name], projects[name])
            if row["github_project"] not in (None, project) or row["evaluator_grant"] not in (None, grant):
                raise ValueError("refusing to replace a changed binding")
            changed = False
            for chat in db.execute("SELECT * FROM arc_chat WHERE campaign=%s", (name,)).fetchall():
                if (chat["repository"] != project["repository"] or chat["binding"] != name
                        or chat["project"] not in (None, project)):
                    raise ValueError("conversation identity changed")
                if chat["project"] is None:
                    changed = True
                    db.execute("UPDATE arc_chat SET project=%s WHERE id=%s", (Jsonb(project), chat["id"]))
            if row["github_project"] is None or row["evaluator_grant"] is None:
                db.execute("UPDATE arc_campaign SET github_project=%s,evaluator_grant=%s WHERE name=%s",
                           (Jsonb(project), Jsonb(grant), name))
                changed = True
            count += int(changed)
        return count


def main():
    import argparse
    from pathlib import Path
    from arc_lab.controller.storage import connect

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("policies", type=Path)
    parser.add_argument("projects", type=Path)
    parser.add_argument("--digest", required=True, help="Reviewed SHA-256 of the policy snapshot")
    parser.add_argument("--apply", action="store_true", help="Commit changes on a drained database")
    args = parser.parse_args()
    with connect() as db:
        count = migrate(db, args.policies.read_bytes(), args.digest,
                        json.loads(args.projects.read_bytes()), apply=args.apply)
    print("Applied" if args.apply else "Preview", count)


if __name__ == "__main__":
    main()
