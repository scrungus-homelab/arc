"""Run only the reviewed package's input producer before protected grading."""

import base64
from dataclasses import dataclass
import re
import time

from ..environment_recipe import Tool, recipe, shell_environment
from . import agent_env, environments, execution, mounted, peer_relay, repository_tools
from .storage import digest, encode
from .workspace import require


@dataclass(frozen=True)
class Request:
    operation: str
    campaign: str
    repository: str
    project: dict | None
    package: str
    script: str
    revision: int
    intent: int
    image: str
    generation: dict
    grants: list


def grants(db, campaign):
    return db.execute(
        """SELECT s.id::text,s.version FROM arc_secret s JOIN arc_secret_grant g
           ON g.secret=s.id WHERE g.campaign=%s ORDER BY s.id""",
        (campaign,),
    ).fetchall()


def request(db, work, campaign):
    spec = work["spec"]
    policy = spec["live"]
    expected = policy.get("criteria", {}).get("prepare_sha256")
    if expected is None or "measurement" in spec:
        return None
    grant = execution.grant_for(campaign)
    require(
        grant
        and grant.get("criteria", {}).get("prepare_sha256") == expected
        and grant["package"] == campaign["package"] == policy["package"]
        and grant["evaluator"] == policy["evaluator"]
    )
    require(isinstance(expected, str) and re.fullmatch("[0-9a-f]{64}", expected))
    generation = environments.current(db, campaign["name"])
    if generation["epoch"]:
        require(generation["base"] == policy["image"])
    return Request(
        str(work["operation"]),
        campaign["name"],
        campaign["repository"],
        campaign.get("github_project"),
        policy["package"],
        expected,
        campaign["revision"],
        campaign["intent_epoch"],
        policy["image"],
        generation,
        grants(db, campaign["name"]),
    )


def source(repo, job):
    repo.deadline = time.monotonic() + 10
    repository_tools.pin_tree(repo, job.package)
    entry = repo.git("ls-tree", "-z", job.package, "--", ".arc/prepare.sh")
    match = re.fullmatch(
        rb"100(?:644|755) blob ([0-9a-f]{40})\t\.arc/prepare\.sh\x00", entry
    )
    require(match)
    oid = match[1].decode()
    repository_tools.fetch_blobs(repo, [oid])
    require(int(repo.git("cat-file", "-s", oid)) <= repository_tools.MAX_TEXT)
    raw = repo.git("cat-file", "blob", oid)
    require(digest(raw) == job.script)
    return raw.decode()


def run(db, repository, job):
    def authorized():
        return bool(
            db.execute(
                """SELECT 1 FROM arc_work w JOIN arc_campaign c ON c.name=w.campaign
               WHERE w.operation=%s AND w.campaign=%s AND c.desired='running'
               AND c.run_intent='running' AND c.revision=%s AND c.approved::text=w.spec->>'revision'
               AND c.intent_epoch=%s AND NOT c.identity_hold AND w.cancel_reason IS NULL
               AND w.state IN ('reserved','dispatching','submitted')""",
                (job.operation, job.campaign, job.revision, job.intent),
            ).fetchone()
            and grants(db, job.campaign) == job.grants
            and environments.current(db, job.campaign)["epoch"]
            == job.generation["epoch"]
        )

    with repository(
        job.campaign, job.repository, *([job.project] if job.project else [])
    ) as repo:
        script = source(repo, job)
    generation = job.generation
    values = agent_env.resolve(db, job.campaign)
    require(authorized())
    packet = dict(
        purpose="prepare",
        campaign=job.campaign,
        files={"prepare.sh": script},
        script="exec /bin/sh prepare.sh",
        environment=shell_environment(generation["inventory"]) | values,
        recipe=(
            recipe(job.image, [Tool(**t) for t in generation["inputs"]])
            if generation["epoch"]
            else None
        ),
        image=environments.image_for(
            dict(live=dict(image=job.image), environment=generation)
        ),
    )
    result = peer_relay.exchange(packet, authorized)
    require(authorized() and set(result) == {"prepared"})
    data = base64.b64decode(result["prepared"], validate=True)
    require(0 < len(data) <= mounted.MAX_HANDOFF)
    require(not any(v.encode() in data for v in values.values()))
    return data
