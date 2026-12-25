import json
import os
import socket
import tempfile
import threading
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

import test_live_controller
from arc_lab.controller import chat_context, chat_session, session, transfer


def answer(text="Next experiment: measure 100 repeated lookups"):
    return dict(state="finished",thread=str(uuid.uuid4()),turn=str(uuid.uuid4()),text=text,usage=dict(input_tokens=2,output_tokens=1))


class Transport(unittest.TestCase):
    def test_stream_reconnect_and_no_retry(self):
        root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(session,"PROFILE",root/"login"))
        def request():
            a,b=socket.socketpair()
            self.addCleanup(a.close)
            self.addCleanup(b.close)
            a.settimeout(5)
            worker=threading.Thread(target=chat_session.exchange,args=(b,),daemon=True)
            worker.start()
            return a,worker
        def run(client,prompt):
            client.delta("ok")
            return answer()
        with (patch.object(chat_session,"_grant",return_value=dict(chatgptAccountId="account",accessToken="dummy")),
              patch.object(chat_session.Conversation,"_start"),
              patch.object(chat_session.Conversation,"_reply",run)):
            channel,worker=request()
            packet=dict(thread=str(uuid.uuid4()),request=str(uuid.uuid4()),message="test",allowance=10)
            transfer.send(channel,session.encode(packet))
            self.assertEqual(json.loads(transfer.receive(channel))["delta"],"ok")
            response=transfer.receive(channel)
            transfer.send(channel,session.encode(dict(close=True)))
            worker.join(5)
            self.assertFalse(worker.is_alive())
        channel,worker=request()
        transfer.send(channel,session.encode(dict(packet,recover=True)))
        self.assertEqual(response,transfer.receive(channel))
        transfer.send(channel,session.encode(dict(close=True)))
        worker.join(5)

    def test_excerpts_bound_and_filter(self):
        class Repo:
            def git(self,cmd,*args):
                if cmd=="ls-tree":
                    return b"100644 blob aa 25\tREADME.md\x00100644 blob bb 40\tbench/run.py\x00120644 blob cc 3\tlink.py\x00100644 blob dd 8\tprotected/test.py\x00100644 blob ee 5\t.env\x00"
                return {"aa":b"lookup includes setup","bb":b"def lookup(): pass"}[args[1]]
        items=chat_context.excerpts(Repo(),"a"*40,"lookup")
        self.assertEqual({i["path"] for i in items},{"README.md","bench/run.py"})


@unittest.skipUnless(os.getenv("ARC_TEST_POSTGRES")=="1","disposable Postgres required")
class Ledger(unittest.TestCase):
    connection=test_live_controller.Research.connection
    change=test_live_controller.Research.change
    work=test_live_controller.Research.work

    def setUp(self):
        from arc_lab.controller import chat,chat_runtime
        self.chat,self.runtime_module=chat,chat_runtime
        test_live_controller.Research.setUp(self)
        self.enterContext(patch.dict(os.environ,ARC_ROUTED="1",ARC_GIT_STACK="owner"))
        self.send=dict(verb="send",campaign="demo",kind="question",body="How is the latest run going?",request=str(uuid.uuid4()))
        self.db.execute("UPDATE arc_campaign SET budget=100")
        self.enterContext(patch("arc_lab.controller.live.policy",return_value=dict(reserve=5)))

    def test_running_chat_and_guidance(self):
        self.runtime.pending=True
        self.leader.tick()
        self.leader.tick()
        work=self.work()
        self.assertIsNotNone(work)
        initial=self.db.execute("SELECT * FROM arc_turn").fetchall()
        self.assertTrue(initial)
        m=self.chat.command(self.db,self.send)
        self.assertIsNone(m["messages"][0]["guidance"])
        self.assertEqual(self.chat.command(self.db,self.send),m)
        with self.assertRaises(ValueError):
            self.chat.command(self.db,dict(self.send,body="changed"))
        self.assertEqual(self.runtime_module.claim(self.db)["reserved"],90)
        self.runtime_module.finish(self.db,self.send["request"],answer())
        self.runtime_module.finish(self.db,self.send["request"],answer())
        msg=dict(self.send,request=str(uuid.uuid4()),body="Yeah, try that next")
        result=self.chat.command(self.db,msg)
        self.assertEqual(self.chat.command(self.db,msg),result)
        self.assertTrue(result["messages"][-1]["guidance"])
        self.runtime_module.finish(self.db,msg["request"],answer())
        for text in ["Stop everything","Please pause this","Try increasing the budget","“try that next”","What if we test A?"]:
            msg=dict(self.send,request=str(uuid.uuid4()),body=text)
            self.assertIsNone(self.chat.command(self.db,msg)["messages"][-1]["guidance"])
            self.runtime_module.finish(self.db,msg["request"])
        self.assertEqual(self.db.execute("SELECT count(*) n FROM arc_node WHERE kind='guidance'").fetchone()["n"],1)
        self.assertEqual(self.db.execute("SELECT * FROM arc_turn").fetchall(),initial)
        self.assertEqual(self.work(),work)
        self.assertEqual(self.db.execute("SELECT desired,spent,chat_reserved FROM arc_campaign").fetchone(),dict(desired="running",spent=6,chat_reserved=0))
        self.assertEqual(len(self.runtime.sent),1)

    def test_budget_and_thread_scope(self):
        self.db.execute("UPDATE arc_campaign SET ceiling=10")
        with self.assertRaisesRegex(ValueError,"unreserved"):
            self.chat.command(self.db,self.send)
        self.change("pause",revision=2)
        msg=self.chat.command(self.db,self.send)
        with self.assertRaises(ValueError):
            self.change("budget",revision=3,budget=5)
        with self.assertRaises(ValueError):
            self.chat.command(self.db,dict(self.send,thread=str(uuid.uuid4()),verb="read"))
        self.runtime_module.finish(self.db,self.send["request"],answer())
        self.assertEqual(self.chat.command(self.db,dict(self.send,verb="read"))["spent"],3)
        with self.assertRaises(ValueError):
            self.chat.command(self.db,dict(self.send,campaign="wrong",thread=str(msg["thread"])))

    def test_setup_carries_charges_only(self):
        args=dict(name="other",repository="owner/other",verb="send",kind="objective",budget=30,
                  body="Try another algorithm",request=str(uuid.uuid4()))
        data=self.chat.command(self.db,args)
        self.assertIsNone(data["messages"][-1]["guidance"])
        def create(budget):
            return self.change("create",name="other",mode="subscription",package="a"*40,model="demo",budget=budget)
        with self.assertRaisesRegex(ValueError,"receipt"):
            create(30)
        self.runtime_module.finish(self.db,args["request"],answer("Test lookups"))
        second=dict(args,request=str(uuid.uuid4()),parent=args["request"],body="Include construction")
        self.chat.command(self.db,second)
        self.runtime_module.finish(self.db,second["request"],answer("Time index construction and lookups."))
        with self.assertRaisesRegex(ValueError,"Preview changed"):
            self.chat.command(self.db,dict(args,verb="accepted"))
        self.chat.command(self.db,dict(second,verb="accepted"))
        with self.assertRaisesRegex(ValueError,"below"):
            create(5)
        row=create(30)
        self.assertEqual((row["spent"],row["desired"]),(6,"paused"))
        history=self.chat.command(self.db,dict(campaign="other",verb="read"))
        self.assertEqual(history["thread"],data["thread"])
        self.assertEqual(history["messages"][-1]["review"],"accepted")
        self.assertFalse(self.db.execute("SELECT 1 FROM arc_node WHERE campaign='other' AND kind='guidance'").fetchone())
