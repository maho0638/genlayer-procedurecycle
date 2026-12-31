"""Offline host tests. The fake SDK is NOT GenVM or live consensus."""
import importlib.util
import itertools
import json
from pathlib import Path
import sys
import types
import unittest

ROOT = Path(__file__).resolve().parents[1]
IS_FLOW = (ROOT / "contracts" / "flow_taint.py").exists()
FILE = ROOT / "contracts" / ("flow_taint.py" if IS_FLOW else "procedure_cycle.py")

class UserError(ValueError):
    pass

class Return:
    def __init__(self, calldata):
        self.calldata = calldata

fake = types.ModuleType("genlayer")
fake.contract = types.SimpleNamespace(Contract=object)
fake.Address = str
fake.TreeMap = dict
fake.storage = types.SimpleNamespace(TreeMap=dict)
fake.public = types.SimpleNamespace(write=lambda f: f, view=lambda f: f)
fake.message = types.SimpleNamespace(sender_address="alice")
fake.vm = types.SimpleNamespace(UserError=UserError, Return=Return)
def run_nondet(leader, validator):
    result = leader()
    if not validator(Return(result)):
        raise UserError("Consensus rejected")
    return result
fake.vm.run_nondet = run_nondet
answers = []
def prompt(*args, **kwargs):
    if not answers:
        raise RuntimeError("No model response")
    value = answers.pop(0)
    if isinstance(value, Exception):
        raise value
    return value
fake.nondet = types.SimpleNamespace(exec_prompt=prompt)
sys.modules["genlayer"] = fake
spec = importlib.util.spec_from_file_location("tested_contract", FILE)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
Contract = module.FlowTaint if IS_FLOW else module.ProcedureCycle

def make():
    c = Contract()
    c.receipts = {}
    return c

def dump(x):
    return json.dumps(x)

class Common(unittest.TestCase):
    def setUp(self):
        answers.clear()
        fake.message.sender_address = "alice"
        self.c = make()

    def test_missing_and_bad_ids(self):
        for bad in ("", "bad:id", "x"*49, "a/b"):
            with self.assertRaises(UserError):
                self.c.get_receipt("alice", bad)
        with self.assertRaises(UserError):
            self.c.get_receipt("alice", "missing")

    def test_case_namespace_and_immutable(self):
        if IS_FLOW:
            inp = dump([
                {"id":"s","kind":"SOURCE","parents":[],"text":"synthetic secret"},
                {"id":"t","kind":"TRANSFORM","parents":["s"],"text":"Base64 encode"},
                {"id":"o","kind":"SINK","parents":["t"],"text":"public output"}])
            response = {"t":"PRESERVE"}
        else:
            inp = dump([{"id":"a","text":"A must finish before B"},
                        {"id":"b","text":"B starts after A"}])
            response = {"complete":True,"edges":[["a","b"]]}
        answers.extend([response,response])
        self.c.analyze("case", inp)
        original = self.c.get_receipt("alice","case")
        with self.assertRaises(UserError):
            self.c.analyze("case", inp)
        fake.message.sender_address = "bob"
        answers.extend([response,response])
        self.c.analyze("case",inp)
        self.assertEqual(original,self.c.get_receipt("alice","case"))
        self.assertEqual(len(self.c.receipts),2)

    def test_consensus_disagreement_never_writes(self):
        if IS_FLOW:
            inp = dump([{"id":"s","kind":"SOURCE","parents":[],"text":"secret"},
                        {"id":"t","kind":"TRANSFORM","parents":["s"],"text":"copy"},
                        {"id":"o","kind":"SINK","parents":["t"],"text":"export"}])
            answers.extend([{"t":"PRESERVE"},{"t":"REMOVE"}])
        else:
            inp = dump([{"id":"a","text":"A before B"},{"id":"b","text":"B"}])
            answers.extend([{"complete":True,"edges":[["a","b"]]},
                            {"complete":True,"edges":[["b","a"]]}])
        with self.assertRaises(UserError):
            self.c.analyze("case", inp)
        self.assertEqual(self.c.receipts,{})

    def test_malformed_model_fails_closed(self):
        if IS_FLOW:
            inp = dump([{"id":"s","kind":"SOURCE","parents":[],"text":"secret"},
                        {"id":"t","kind":"TRANSFORM","parents":["s"],"text":"copy"},
                        {"id":"o","kind":"SINK","parents":["t"],"text":"export"}])
        else:
            inp = dump([{"id":"a","text":"first"},{"id":"b","text":"second"}])
        answers.extend([{},{}])
        self.c.analyze("x",inp)
        r=json.loads(self.c.get_receipt("alice","x"))
        if IS_FLOW:
            self.assertEqual(r["sinks"]["o"],"REVIEW")
        else:
            self.assertEqual(r["analysis"]["status"],"REVIEW")

@unittest.skipIf(IS_FLOW, "procedure-only")
class Procedure(unittest.TestCase):
    def test_all_three_node_graphs(self):
        c=make()
        ids=["a","b","c"]
        possibilities=list(itertools.product(ids,repeat=2))
        for mask in range(1<<len(possibilities)):
            edges=[list(e) for i,e in enumerate(possibilities) if mask & (1<<i)]
            reach={(a,b) for a,b in edges}
            for k in ids:
                reach |= {(i,j) for i in ids for j in ids if (i,k) in reach and (k,j) in reach}
            cyclic=any((i,i) in reach for i in ids)
            g=c._graph(ids,edges)
            self.assertEqual(g["status"],"CYCLE" if cyclic else "ACYCLIC",edges)
            if cyclic:
                cycle=g["cycle"]
                self.assertGreaterEqual(len(cycle),2)
                self.assertEqual(cycle[0],cycle[-1])
                self.assertTrue(all([a,b] in edges for a,b in zip(cycle,cycle[1:])))
            else:
                order=g["order"]
                self.assertEqual(set(order),set(ids))
                self.assertTrue(all(order.index(a)<order.index(b) for a,b in edges))

    def test_invalid_inputs(self):
        c=make()
        for raw in ("{}", "not json", '[{"id":"a","text":"x"},{"id":"a","text":"y"}]',
                    '[{"id":"bad:id","text":"x"},{"id":"b","text":"y"}]'):
            with self.assertRaises(UserError):
                c.analyze("x",raw)
        self.assertEqual(c.receipts,{})

    def test_bad_edges_and_duplicates(self):
        c=make()
        self.assertFalse(c._normalize({"complete":True,"edges":[["a","z"]]},["a","b"])["complete"])
        self.assertEqual(c._normalize({"complete":True,"edges":[["a","b"],["a","b"]]},["a","b"])["edges"],[["a","b"]])

@unittest.skipUnless(IS_FLOW, "flow-only")
class Flow(unittest.TestCase):
    def setUp(self):
        self.c=make()
        self.nodes=[
            {"id":"s","kind":"SOURCE","parents":[],"text":"synthetic identity"},
            {"id":"r","kind":"TRANSFORM","parents":["s"],"text":"remove all identifiers"},
            {"id":"p","kind":"TRANSFORM","parents":["s"],"text":"base64 encode"},
            {"id":"a","kind":"SINK","parents":["r"],"text":"public"},
            {"id":"b","kind":"SINK","parents":["r","p"],"text":"public join"}]

    def test_branch_and_join(self):
        nodes,order=self.c._parse(dump(self.nodes))
        self.assertEqual(self.c._trace(nodes,order,{"r":"REMOVE","p":"PRESERVE"}),
                         {"a":"NO_DECLARED_PATH","b":"RISK"})
        self.assertEqual(self.c._trace(nodes,order,{"r":"REMOVE","p":"UNKNOWN"})["b"],"REVIEW")
        self.assertEqual(self.c._trace(nodes,order,{"r":"PRESERVE","p":"UNKNOWN"})["b"],"RISK")

    def test_cycle_dangling_duplicate_and_sink_parent(self):
        for change in ("cycle","dangling","duplicate","sinkparent"):
            n=json.loads(dump(self.nodes))
            if change=="cycle": n[1]["parents"]=["p"]; n[2]["parents"]=["r"]
            if change=="dangling": n[1]["parents"]=["missing"]
            if change=="duplicate": n[1]["id"]="s"
            if change=="sinkparent": n[1]["parents"]=["a"]
            with self.assertRaises(UserError, msg=change):
                self.c._parse(dump(n))

    def test_input_order_is_irrelevant(self):
        a,ao=self.c._parse(dump(self.nodes))
        b,bo=self.c._parse(dump(list(reversed(self.nodes))))
        self.assertEqual(a,b)
        self.assertEqual(ao,bo)

    def test_unknown_and_invalid_labels(self):
        self.assertEqual(self.c._labels({"r":"REMOVE"},["r","p"]),{"r":"UNKNOWN","p":"UNKNOWN"})
        self.assertEqual(self.c._labels({"r":"REMOVE","p":True},["r","p"]),{"r":"UNKNOWN","p":"UNKNOWN"})

if __name__ == "__main__":
    unittest.main()

