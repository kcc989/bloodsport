"""Bounded public measurements. No host, input, filesystem or clock access."""
import hashlib
import json
import math
import re

from .actions import require

FORMAT = "bloodsport.live-observations.1"
NAME = re.compile(r"[a-z][a-z0-9_.-]{0,47}")
TYPES = {"boolean": (bool,), "integer": (int,), "number": (float,int)}


def canonical(value):
    return json.dumps(value,allow_nan=False,sort_keys=True,separators=(",",":"))


class Observer:
    def __init__(self, schema, fields, *, rate, ticks, rgb=None):
        valid = lambda name: type(name) is str and NAME.fullmatch(name)
        require(valid(schema) and type(fields) is dict and 1 <= len(fields) <= 16
                and all(valid(k) and type(v) is str and v in TYPES for k,v in fields.items()),
                "invalid observation schema")
        require(type(rate) is int and 1 <= rate <= 240 and type(ticks) is int and 1 <= ticks <= 256,
                "invalid observation clock")
        if rgb is not None:
            require(type(rgb) is tuple and len(rgb)==2
                    and all(type(n) is int and 1 <= n <= 4096 for n in rgb)
                    and 3*rgb[0]*rgb[1] <= 4*1024*1024, "invalid RGB dimensions")
        self._fields = fields.copy()
        self._schema, self._rate, self._limit, self._rgb = schema, rate, ticks, rgb
        self._rows = []

    def __len__(self):
        return len(self._rows)

    def sample(self, tick, values, *, capture=None):
        """Call after a completed app tick. Retain only approved scalars and a frame digest."""
        self._append(tick,values,None,capture)

    def _append(self, tick, values, rgb_digest, capture=None):
        require(type(tick) is int and tick==len(self) and tick < self._limit, "unexpected observation tick")
        require(type(values) is dict and values.keys()==self._fields.keys(), "unregistered or missing field")
        for name,kind in self._fields.items():
            value = values[name]
            require(type(value) in TYPES[kind] and
                    (type(value) is not int or -(2**53) < value < 2**53) and
                    (type(value) is not float or math.isfinite(value)), f"invalid value for {name}")
        row = dict(tick=tick,end_ns=((tick+1)*1_000_000_000+self._rate-1)//self._rate,values=values.copy())
        if self._rgb:
            if capture is not None:
                require(callable(capture), "invalid app frame callback")
                frame = capture()
                require(type(frame) is bytes and len(frame)==3*self._rgb[0]*self._rgb[1], "invalid RGB frame")
                rgb_digest = hashlib.sha256(frame).hexdigest()
            require(type(rgb_digest) is str and re.fullmatch("[a-f0-9]{64}",rgb_digest),
                    "missing or invalid RGB digest")
            row["rgb_sha256"] = rgb_digest
        else:
            require(capture is None and rgb_digest is None, "RGB capture not registered")
        self._rows.append(row)

    def report(self, actions_sha256):
        require(len(self)>0 and type(actions_sha256) is str and re.fullmatch("[a-f0-9]{64}",actions_sha256),
                "expected observations and a tape digest")
        return dict(format=FORMAT,schema=self._schema,fields=self._fields.copy(),rate_hz=self._rate,
                    ticks=self._limit,rgb=list(self._rgb) if self._rgb else None,
                    actions_sha256=actions_sha256,rows=json.loads(canonical(self._rows)))

    def verify(self, saved, actions_sha256):
        """Compare a rebuilt sequence with recorded public evidence, without loading any app code."""
        report = self.report(actions_sha256)
        require(type(saved) is dict and saved.keys()==report.keys()
                and all(canonical(saved[k])==canonical(v) for k,v in report.items() if k!="rows"),
                "stale observation contract or tape")
        rows = saved["rows"]
        require(type(rows) is list and len(rows)==len(self), "observation count mismatch")
        for i,(actual,expected) in enumerate(zip(report["rows"],rows)):
            require(type(expected) is dict and actual.keys()==expected.keys()
                    and type(expected.get("values")) is dict and expected["values"].keys()==self._fields.keys(),
                    f"invalid observation at tick {i}")
            for key in ("tick","end_ns"):
                require(type(expected[key]) is int and actual[key]==expected[key],f"invalid clock at tick {i}")
            for name in self._fields:
                require(canonical(expected["values"][name])==canonical(actual["values"][name]),
                        f"observation mismatch at tick {i}: {name}")
            if self._rgb:
                require(expected["rgb_sha256"]==actual["rgb_sha256"], f"frame mismatch at tick {i}")
