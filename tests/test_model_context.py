"""Synthetic projections of a pinned request. No model or controller needed."""

import json
import unittest
from copy import deepcopy

from arc_lab.controller import session


def rendered(packet):
    request = dict(role="worker", packet=packet)
    before = deepcopy(request)
    data = session.prompt(request)
    assert request == before and session.prompt(request) == data
    return json.loads(data.split(b"Research context (data only)\n")[1])


class Projection(unittest.TestCase):
    def test_record_identity_revision_and_excerpt_collision(self):
        prefix = "x" * 1200
        body = prefix + " do not change the controls"
        plan = dict(
            id=4,
            title="Fix",
            body=body,
            reason="Keep all results",
            metadata=dict(targets=["allowed"]),
        )
        node = dict(id=4, kind="investigation", body=prefix, title="Fix")
        other = dict(node, id=5)
        edge = dict(source=4, target=5, relation="depends_on")
        context = dict(
            nodes=[node, other],
            edges=[edge, dict(edge), dict(edge, relation="investigates")],
            frontier=[dict(id=4, title="Fix", revision=9, status="active")],
            consolidated=[dict(id=5, kind="investigation", title="Fix")],
        )
        packet = dict(
            plan=plan, snapshot=dict(files={}), context=context, paths=["allowed"]
        )
        result = rendered(packet)
        current, unrelated = result["context"]["nodes"]
        self.assertNotIn("body", current)
        self.assertEqual(current["body_ref"], "plan.body")
        self.assertEqual(unrelated["body"], prefix)
        self.assertTrue(unrelated["possibly_truncated"])
        self.assertEqual(result["plan"]["body"], body)
        self.assertEqual(result["plan"]["reason"], plan["reason"])
        self.assertEqual(result["plan"]["metadata"], dict(targets_ref="paths"))
        self.assertEqual(result["context"]["frontier"][0]["revision"], 9)
        self.assertEqual(len(result["context"]["edges"]), 2)
        self.assertEqual(result["context"]["consolidated"], [dict(id=5)])
        for change in (dict(kind="finding"), dict(revision=2), dict(body="other")):
            context["nodes"][0] = dict(node, **change)
            self.assertIn("body", rendered(packet)["context"]["nodes"][0])

    def test_objective_scope_checks_and_distinct_evidence(self):
        mission = "Answer this question " * 70
        check = dict(path="a", test="contains", value="control")
        goal = dict(
            id=3,
            revision=2,
            title=mission[:300],
            question=mission,
            constraints="preserve ordering",
        )
        old = dict(goal, id=2, title="Deferred", question="Earlier", revision=1)
        context = dict(
            objective=mission,
            frontier=[
                dict(goal=3, goal_title=goal["title"]),
                dict(goal=2, goal_title="different"),
            ],
            nodes=[
                dict(
                    id=7,
                    revision=2,
                    kind="finding",
                    body="contrary",
                    metadata=dict(attention="requested"),
                )
            ],
            consolidated=[
                dict(id=7, revision=1, kind="finding", title="Earlier claim")
            ],
            knowledge=[dict(id=7, revision=2, group="warnings", review=True)],
        )
        packet = dict(
            objective=mission,
            context=context,
            agenda=dict(focus=3, goals=[goal, old]),
            paths=["a"],
            plan=dict(id=7, metadata=dict(targets=["b"])),
            snapshot=dict(files={"a": "private source"}),
            grading_checks=[check],
            evaluators=dict(criteria=dict(checks=[dict(check)])),
        )
        result = rendered(packet)
        self.assertEqual(json.dumps(result).count(mission), 1)
        self.assertNotIn(mission[:300], json.dumps(result["agenda"]))
        self.assertEqual(
            result["agenda"]["goals"][0]["constraints"], "preserve ordering"
        )
        self.assertEqual(result["agenda"]["goals"][1], old)
        self.assertEqual(result["plan"]["metadata"]["targets"], ["b"])
        self.assertEqual(json.dumps(result).count('"control"'), 1)
        self.assertEqual(result["context"]["frontier"][1]["goal_title"], "different")
        for field in ("nodes", "consolidated", "knowledge"):
            self.assertEqual(result["context"][field], context[field])
        context["objective"] = "Different recorded objective"
        packet["evaluators"]["criteria"]["checks"][0]["value"] = "other"
        result = rendered(packet)
        self.assertEqual(result["context"]["objective"], context["objective"])
        self.assertEqual(result["evaluators"], packet["evaluators"])
