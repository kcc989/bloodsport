"""Run from tools/cli with python3 -m unittest recording.test_observations."""
import json
import unittest
from .observations import Observer

SHA = "1"*64


class PublicEvidence(unittest.TestCase):
    def test_tick_identity_and_copy(self):
        fields = {"load":"integer","open":"boolean","speed":"number"}
        record = Observer("yard.1",fields,rate=60,ticks=3)
        fields["hidden"] = "integer"
        state = dict(load=3,open=True,speed=0.25)
        for tick in range(3):
            record.sample(tick,state)
        state["load"] = 4
        rows = record.report(SHA)["rows"]
        self.assertEqual([r["end_ns"] for r in rows],[16666667,33333334,50000000])
        self.assertEqual(rows[0]["values"]["load"],3)
        self.assertNotIn("rgb_sha256",rows[0])
        rows[0]["values"]["load"] = 9
        self.assertEqual(record.report(SHA)["rows"][0]["values"]["load"],3)
        with self.assertRaises(ValueError):
            record.sample(3,state)

    def test_private_fields_and_limits(self):
        record = Observer("yard.1",{"load":"integer"},rate=20,ticks=2)
        def denied():
            self.fail("readback must not run before validation and explicit RGB registration")
        for value in [{"hidden":4,"load":0},{},{"load":False},{"load":2**53},{"load":1}]:
            with self.assertRaises(ValueError):
                record.sample(0,value,capture=denied)
        with self.assertRaises(ValueError):
            record.sample(1,{"load":0})
        with self.assertRaises(ValueError):
            Observer("yard.1",{"key":"text"},rate=10,ticks=40)
        with self.assertRaises(ValueError):
            Observer("yard.1",{"n":"number"},rate=10,ticks=257)
        with self.assertRaises(ValueError):
            Observer("yard.1",{"n":"number"},rate=10,ticks=40,rgb=(4096,4096))
        with self.assertRaises(ValueError):
            Observer("yard.1",{"n":"number"},rate=10,ticks=40).sample(0,{"n":float("nan")})

    def test_digest_and_first_difference(self):
        record = Observer("yard.1",{"signal":"boolean"},rate=20,ticks=2,rgb=(2,1))
        with self.assertRaises(ValueError):
            record.sample(0,dict(signal=True),capture=lambda:b"bad")
        for tick in range(2):
            record.sample(tick,dict(signal=True),capture=lambda:b"abcdef")
        original = record.report(SHA)
        record.verify(original,SHA)
        self.assertNotIn("abcdef",json.dumps(original))
        with self.assertRaisesRegex(ValueError,"stale"):
            record.verify(original,"2"*64)
        for key,value in [("tick",True),("end_ns",0),("rgb_sha256","x"),("values",{"signal":1})]:
            bad = record.report(SHA)
            bad["rows"][1][key] = value
            with self.assertRaisesRegex(ValueError,"tick 1"):
                record.verify(bad,SHA)
        record.verify(original,SHA)
