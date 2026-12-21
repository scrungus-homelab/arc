import sqlite3
import unittest
from arc_lab.bounded_loop import run



class BoundedLoop(unittest.TestCase):
    def test_second_decision_consumes_first_and_cannot_replay(self):
        db = sqlite3.connect(":memory:")

        def planner(packet):
            choice = "A" if not packet["results"] else "stop"
            if choice == "stop":
                self.assertEqual(packet["results"][0]["summary"], 42)
                self.assertNotIn("A", packet["available"])
            return dict(
                choice=choice,
                rationale="because",
                prediction="effect",
                alternatives="B",
            ), {"thread": str(packet["turn"]), "usage": {"input_tokens": 3, "output_tokens": 1}}

        menu = {"A": "fixed", "B": "another fixed"}
        report = run(db, "brief", menu, planner, lambda key: ({"x": 1}, 42))
        self.assertEqual((report["planner_calls"], report["experiments"]), (2, 1))
        self.assertEqual(run(db, "brief", menu, None, None), report)

    def test_pending_admission_is_never_redispatched(self):
        db = sqlite3.connect(":memory:")

        def crash(_):
            raise TimeoutError()

        with self.assertRaises(TimeoutError):
            run(db, "brief", {}, crash, None)
        with self.assertRaises(RuntimeError):
            run(db, "brief", {}, None, None)
