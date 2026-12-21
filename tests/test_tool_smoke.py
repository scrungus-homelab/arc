import unittest

from arc_lab.controller.tool_smoke import COMMAND, verify


class ToolSmoke(unittest.TestCase):
    def setUp(self):
        self.challenge = "a" * 32
        self.usage = {"input_tokens": 101, "output_tokens": 7}
        command = dict(type="command_execution", id="tool", command=COMMAND)
        self.events = [
            dict(type="thread.started", thread_id="private"),
            dict(type="turn.started"),
            dict(type="item.started", item=command),
            dict(type="item.completed", item=dict(command, status="completed", exit_code=0,
                                                  aggregated_output=self.challenge + "\n")),
            dict(type="item.completed", item=dict(type="agent_message", text=self.challenge)),
            dict(type="turn.completed", usage=self.usage),
        ]

    def test_redacted_success(self):
        self.assertEqual(verify(self.events, self.challenge, 0),
                         dict(passed=True, usage=self.usage))

    def test_failed_checks_preserve_known_usage(self):
        for events, challenge, code in [
            (self.events, self.challenge, 1),
            (self.events, "b" * 32, 0),
            (self.events[:2] + self.events[4:], self.challenge, 0),
            (self.events[:4] + self.events[2:], self.challenge, 0),
        ]:
            self.assertEqual(verify(events, challenge, code), dict(passed=False, usage=self.usage))
        for field, value in [("id", "wrong"), ("command", "unexpected"),
                             ("exit_code", 1), ("aggregated_output", "wrong")]:
            item = self.events[3]["item"]
            original = item[field]
            item[field] = value
            self.assertFalse(verify(self.events, self.challenge, 0)["passed"])
            item[field] = original

    def test_unknown_usage(self):
        for events in ([], self.events[:-1], self.events + [None],
                       self.events[:-1] + [dict(type="turn.completed", usage={})]):
            self.assertEqual(verify(events, self.challenge, 0), dict(passed=False, usage=None))
