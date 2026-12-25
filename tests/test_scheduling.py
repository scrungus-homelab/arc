"""Campaign admission, wake and cancellation boundaries with synthetic evidence."""
import os
import unittest
import uuid
from unittest.mock import patch

import test_controller as base
from arc_lab.controller.mcp import registry


class Permissions(unittest.TestCase):
    def test_scoped_readers_and_writes(self):
        for role in ("worker","research_worker","k_worker","k_research_worker"):
            registry.check(role,"agents.list",{})
            for name, args in (
                ("campaign.capacity",{}),
                ("investigations.cancel",dict(id=1,expected_revision=1,reason="duplicate",request_id="x")),
                ("investigations.create",dict(title="a",body="b",wake_policy={},request_id="x")),
                ("research.record_finding",dict(title="a",body="b",notify_mastermind=True,request_id="x")),
            ):
                with self.assertRaises(ValueError):
                    registry.check(role,name,args)
        for role in ("mastermind","analist","k_analist","k_research_analist"):
            registry.check(role,"campaign.capacity",{})


@unittest.skipUnless(os.getenv("ARC_TEST_POSTGRES")=="1","disposable PostgreSQL required")
class Scheduling(unittest.TestCase):
    connection=base.Controller.connection
    change=base.Controller.change

    def setUp(self):
        from arc_lab.controller import scheduling,graph
        from arc_lab.controller.mcp import coordination
        base.Controller.setUp(self)
        self.s,self.g,self.m=scheduling,graph,coordination
        self.change("create")
        self.change("create",name="other")
        self.c=dict(name="demo",config={},approved=1,budget=1100,ceiling=1000,spent=0,desired="running")
        self.p=dict(reserve=600,transport="mounted-v1")
        self.op=uuid.uuid4()
        self.t=dict(operation=self.op,campaign="demo",role="worker")
        self.db.execute("""INSERT INTO arc_work (operation,campaign,generation,state,lane,reserved_tokens,spec)
            VALUES (%s,'demo',1,'submitted','worker',600,'{}')""",(self.op,))

    def add(self,title,c="demo",**kw):
        return self.g.add(self.db,c,dict(kind="investigation",title=title,body="scope",**kw),"mastermind")

    def signal(self,seen=0,idle=False):
        return self.s.signals(self.db,self.c,seen,idle)

    def test_shared_reservations_and_slot_downgrade(self):
        with patch.dict(os.environ,ARC_SUBSCRIPTION_SLOTS="2"):
            cap=self.s.capacity(self.db,self.c,self.p)
            self.assertEqual(cap["available"],400)
            self.assertEqual(cap["inference"]["effective"],2)
            self.assertEqual(self.s.reserve_amount(self.p,cap["available"],False),0)
            self.assertEqual(self.s.capacity(self.db,dict(self.c,chat_reserved=120),self.p)["available"],280)
            self.assertEqual(self.s.limit(dict(self.c,config={"concurrency":1}),self.p),1)
        with patch.dict(os.environ,ARC_SUBSCRIPTION_SLOTS="1"):
            self.assertEqual(self.s.limit(dict(self.c,config={"concurrency":2}),self.p),1)
        self.db.execute("UPDATE arc_work SET state='unknown'")
        self.assertEqual(self.s.capacity(self.db,self.c,self.p)["reserved"],600)
        self.assertIsNone(self.s.choose(self.db,self.c,self.p))

    def test_overlap_dependencies_snapshots_and_withdrawal(self):
        foreign=self.add("foreign","other",targets=["table"])
        first=self.add("measure",targets=["table"])
        self.assertEqual(first,self.add("MEASURE",targets=["table"],wake_policy={"on_completion":False}))
        second=self.add("follow",depends_on=[first],priority=100)
        self.assertEqual([r["id"] for r in self.s.ready(self.db,"demo")],[first])
        with self.assertRaises(ValueError):self.add("foreign ref",depends_on=[foreign])
        result=self.m.overlap(self.db,"demo",dict(title="unrelated",targets=["table"]))
        self.assertEqual([r["id"] for r in result["matches"]],[first])
        snapshot=self.m.frontier(self.db,"demo",{})["snapshot"]
        self.g.select(self.db,"demo",self.op,first)
        self.assertIn("error",self.m.frontier(self.db,"demo",dict(snapshot=snapshot)))
        for key,revision,status in ((first,2,"draining"),(second,1,"cancelled")):
            cmd=dict(id=key,expected_revision=revision,reason="duplicate")
            self.assertEqual(self.m.cancel(self.db,self.t,cmd)[0]["status"],status)
            self.assertIn("error",self.m.cancel(self.db,self.t,cmd)[0])
        self.assertEqual(self.s.capacity(self.db,self.c,self.p)["reserved"],600)
        self.assertTrue(self.s.agents(self.db,"demo")[0]["cancelling"])

    def test_provisional_escalation_coalescing_and_relevance(self):
        source=self.add("a")
        target=self.add("b")
        self.t.update(investigation=source,spec=dict(plan=dict(id=source,metadata=dict(
            wake_policy=dict(early_escalations=["execution_blocked"])))))
        def finding(category="execution_blocked",key=target):
            return self.m.escalate(self.db,self.t,dict(title="finding",body="test",
                escalation=dict(category=category,affects=[key],reason="shared input")),"worker")[0]
        self.assertEqual(finding("invalidated_assumption")["attention"],"category disabled")
        self.assertIsNone(self.signal())
        with self.assertRaises(ValueError):finding(key=self.add("foreign","other"))
        event=finding()
        self.assertEqual(event["status"],"provisional")
        self.assertEqual(finding()["attention"],"already requested")
        self.assertEqual(self.signal()["id"],event["id"])
        self.db.execute("UPDATE arc_frontier SET status='completed' WHERE id=%s",(target,))
        self.assertIsNone(self.signal())
        self.assertEqual(finding()["attention"],"no active target")
        for _ in range(2):self.g.node(self.db,"demo","report","report","done",author="worker")
        self.assertIsNotNone(self.signal())
        seen=self.g.wake(self.db,self.c)["seen"]
        self.assertIsNone(self.signal(seen,True))
        self.g.node(self.db,"demo","decision","decision","plan",author="mastermind")
        self.assertIsNone(self.signal(seen,True))

    def test_challenges_require_current_link(self):
        claim=self.g.node(self.db,"demo","knowledge_ref","fact","claim",author="worker")
        event=self.g.node(self.db,"demo","control","review","contested",author="worker",metadata=dict(challenge=claim))
        self.assertIsNone(self.signal())
        key=self.add("a")
        self.g.edge(self.db,"demo",key,claim,"uses")
        self.g.select(self.db,"demo",self.op,key)
        self.assertEqual(self.signal()["id"],event)
        self.db.execute("UPDATE arc_frontier SET status='completed'")
        self.assertIsNone(self.signal())

    def test_batch_and_idle_fallback(self):
        from psycopg.types.json import Jsonb
        policy=dict(batch="set")
        keys=[self.add(str(i),wake_policy=policy) for i in range(10)]
        self.db.execute("UPDATE arc_work SET spec=%s",(Jsonb(dict(plan=dict(metadata=dict(wake_policy=policy)))),))
        for n,key in enumerate(keys):
            self.g.node(self.db,"demo","report","report","done",author="worker",operation=self.op)
            self.assertIsNone(self.signal())
            self.db.execute("UPDATE arc_frontier SET status=%s WHERE id=%s",("completed" if n else "failed",key))
            self.g.batch_review(self.db,"demo",key)
        self.assertIsNotNone(self.signal())
        seen=self.g.wake(self.db,self.c)["seen"]
        self.assertIsNone(self.signal(seen,True))
        self.db.execute("UPDATE arc_work SET spec=%s",(Jsonb(dict(plan=dict(metadata=dict(wake_policy=dict(on_completion=False))))),))
        self.g.node(self.db,"demo","report","report","done",author="worker",operation=self.op)
        self.assertIsNone(self.signal(seen))
        self.assertIsNotNone(self.signal(seen,True))
