"""Private provisioning RPC over operator exec. No service port or agent endpoint."""

import json
import os
import sys

from ..environment_recipe import Tool
from . import environment_queue as queue, environments as env
from .storage import connect


def binding(base, body):
    (container,) = body["spec"]["template"]["spec"]["containers"]
    mode, manifest = container["args"]
    if (
        mode != "mounted-v1"
        or manifest != body["metadata"]["annotations"]["arc.io/spec"]
    ):
        raise ValueError("invalid manifest")
    volumes = {v["name"]: v for v in body["spec"]["template"]["spec"]["volumes"]}
    claims = [
        volumes[k]["persistentVolumeClaim"]["claimName"] for k in ("input", "output")
    ]
    return "|".join([base, container["image"], manifest, *claims])


def admitted(db, body):
    return bool(
        db.execute(
            """SELECT 1 FROM arc_environment_grant WHERE job=%s AND binding=%s
           AND updated>now()-interval '2 minutes'""",
            (
                body["metadata"]["name"],
                binding(os.environ["ARC_SUBSCRIPTION_IMAGE"], body),
            ),
        ).fetchone()
    )


def grants(db, base):
    # Validate the snapshot sealed at reservation. A newer activation must
    # never change the image or permissions of an existing operation.
    result = {}
    for row in db.execute(
        """
        SELECT w.campaign,w.operation,t.role,t.spec AS body,e.recipe,
               e.result->>'userspace' AS image
        FROM arc_turn t JOIN arc_work w USING(operation)
        JOIN arc_environment_activation a ON a.campaign=w.campaign
          AND a.epoch=(w.spec->'environment'->>'epoch')::bigint
          AND a.build::text=w.spec->'environment'->>'build'
        JOIN arc_environment_plan p ON p.campaign=a.campaign AND p.build=a.build
        JOIN arc_environment e ON e.campaign=a.campaign AND e.build=a.build
        WHERE p.base=%s AND w.spec->'live'->>'image'=p.base AND e.state='ready'
          AND w.spec->'environment'->>'userspace'=e.result->>'userspace'
          AND t.state IN ('dispatching','submitted')
          AND w.state IN ('dispatching','submitted') AND w.cancel_reason IS NULL
    """,
        (base,),
    ):
        name = "arc-" + row["role"] + "-" + str(row["operation"])
        value = binding(base, row["body"])
        if (
            row["body"]["metadata"]["name"] != name
            or value.split("|")[1] != base.split("@")[0] + "@sha256:" + row["image"]
        ):
            raise ValueError("invalid reservation")
        result[name] = dict(
            binding=value, recipe=row["recipe"], campaign=row["campaign"]
        )
    return result


def handle(db, request, base):
    if request["base"] != base:
        raise ValueError("launcher changed")
    action = request["action"]
    if action == "inventory":
        with db.transaction():
            for tool in request["tools"]:
                env.register(db, base, Tool(**tool))
            for target in request.get("seeds", []):
                c = target["campaign"]
                status = db.execute(
                    "SELECT repository FROM arc_campaign WHERE name=%s FOR UPDATE", (c,)
                ).fetchone()
                if (
                    status
                    and status["repository"] == target["repository"]
                    and not env.active(db, c)["epoch"]
                ):
                    if not db.execute(
                        "SELECT 1 FROM arc_environment WHERE campaign=%s AND state<>'failed'",
                        (c,),
                    ).fetchone():
                        env.submit(
                            db,
                            c,
                            0,
                            target["requirements"],
                            "controller",
                            "Initial locked dependencies",
                            base,
                        )
            for row in db.execute(
                "SELECT campaign FROM arc_environment_current WHERE base<>%s ORDER BY campaign",
                (base,),
            ):
                env.ensure_base(db, row["campaign"], base)
        return True
    if action == "claim":
        for row in db.execute(
            """SELECT DISTINCT e.campaign,p.author IN ('controller','chat') AS maintenance
            FROM arc_environment e JOIN arc_environment_plan p USING(campaign,build)
            WHERE e.state NOT IN ('ready','failed') ORDER BY 2 DESC,1"""
        ):
            job = queue.claim(db, row["campaign"], base, maintenance=row["maintenance"])
            if job:
                return job
        return None
    if action == "transition":
        job = request["job"]
        if job["base"] != base:
            raise ValueError("invalid base")
        return queue.transition(
            db,
            job,
            request["stage"],
            failure=request.get("failure"),
            manifest=request.get("manifest"),
            checks=request.get("checks"),
        )
    if action == "grants":
        return grants(db, base)
    if action == "ack":
        with db.transaction():
            allowed = grants(db, base)
            db.execute(
                "DELETE FROM arc_environment_grant WHERE updated<now()-interval '2 minutes'"
            )
            for name, value in request["grants"].items():
                if allowed.get(name, {}).get("binding") == value:
                    db.execute(
                        """INSERT INTO arc_environment_grant(job,binding) VALUES (%s,%s)
                        ON CONFLICT(job) DO UPDATE SET binding=excluded.binding,updated=now()""",
                        (name, value),
                    )
        return True
    raise ValueError("unknown provisioning action")


if __name__ == "__main__":
    with connect() as database:
        print(
            json.dumps(
                handle(
                    database, json.load(sys.stdin), os.environ["ARC_SUBSCRIPTION_IMAGE"]
                ),
                default=str,
            )
        )
