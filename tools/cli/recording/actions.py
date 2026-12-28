"""Bounded digital input for app-defined action maps on the SDK's platform wire."""
import json
import re

# Deliberately exclude typing keys, shortcuts and the start/cancel controls.
CODES = {"Space": 44, "ArrowRight": 79, "ArrowLeft": 80, "ArrowDown": 81, "ArrowUp": 82}
FORMAT = "bloodsport.digital-actions.1"


def require(ok, message):
    if not ok:
        raise ValueError(message)


class Map:
    def __init__(self, schema, bindings, rate=60, ticks=120):
        valid = lambda s: type(s) is str and re.fullmatch(r"[a-z][a-z0-9_.-]{0,47}", s)
        require(valid(schema) and type(bindings) is dict and 1 <= len(bindings) <= len(CODES)
                and all(valid(k) and type(v) is str and v in CODES for k, v in bindings.items())
                and len(set(bindings.values())) == len(bindings), "invalid action map")
        require(type(rate) is int and 1 <= rate <= 240 and type(ticks) is int and 1 <= ticks <= 4096,
                "invalid action clock")
        self.rate, self.ticks, self.schema = rate, ticks, schema
        self.codes = {CODES[v]: k for k, v in bindings.items()}
        self.keys = [*bindings.values(), "Enter", "Escape"]
        self.names = sorted(bindings)

    def record(self, events):
        return dict(format=FORMAT, schema=self.schema, actions=self.names, rate=self.rate,
                    ticks=self.ticks, events=events)

    def encode(self, data):
        self.validate(data)
        return json.dumps(data, sort_keys=True, indent=2).encode() + b"\n"

    def read(self, path):
        require(path.is_file() and not path.is_symlink(), "expected a regular action tape")
        with path.open("rb") as source:
            return self.decode(source.read(16385))

    def decode(self, raw):
        def unique(pairs):
            result = dict(pairs)
            require(len(result) == len(pairs), "duplicate action field")
            return result

        require(type(raw) is bytes and len(raw) <= 16384, "expected at most 16 KiB")
        try:
            data = json.loads(raw.decode("utf-8"), object_pairs_hook=unique)
        except RecursionError:
            raise ValueError("invalid action nesting") from None
        self.validate(data)
        return data

    def validate(self, data):
        require(type(data) is dict and type(data.get("rate")) is int and type(data.get("ticks")) is int
                and data == self.record(data.get("events")), "stale action contract")
        events = data["events"]
        require(type(events) is list and len(events) <= 64, "too many action transitions")
        state = dict.fromkeys(self.names, False)
        last = -1
        seen = set()
        for event in events:
            require(type(event) is dict and event.keys() == {"tick", "action", "held"},
                    "invalid action fields")
            tick, name, held = event["tick"], event["action"], event["held"]
            require(type(tick) is int and last <= tick < self.ticks and tick >= 0
                    and type(name) is str and name in state and type(held) is bool and state[name] != held,
                    "invalid action transition")
            require((tick, name) not in seen, "unsupported same-tick transitions")
            seen.add((tick, name))
            last, state[name] = tick, held
        return events


class Recorder:
    def __init__(self, mapping):
        self.mapping = mapping
        self.start = self.stop = None
        self.enter = False
        self.state = dict.fromkeys(mapping.names, False)
        self.events = []
        self.last = 0

    def tick(self, stamp):
        if self.start is None:
            return 0
        return min(self.mapping.ticks, (stamp-self.start)*self.mapping.rate//1_000_000_000)

    def transition(self, stamp, name, held):
        if self.state[name] == held:
            return
        self.state[name] = held
        tick = self.tick(stamp)
        if self.start is None or tick >= self.mapping.ticks:
            return
        self.events.append(dict(tick=tick, action=name, held=held))
        self.mapping.validate(self.mapping.record(self.events))

    def event(self, kind, code, stamp):
        if kind == 7 or (kind == 1 and code == 41):
            raise ValueError("cancelled")
        if kind == 4:
            require(self.start is None, "cancelled on focus loss")
            self.enter = False
            self.state = dict.fromkeys(self.mapping.names, False)
            return
        if self.stop is not None:
            return
        if kind not in (1, 2) or (code != 40 and code not in self.mapping.codes):
            return
        require(type(stamp) is int and self.last <= stamp < 2**64, "nonmonotonic event timestamp")
        self.last = stamp
        held = kind == 1
        if code != 40:
            self.transition(stamp, self.mapping.codes[code], held)
            return
        pressed = held and not self.enter
        self.enter = held
        if not pressed:
            return
        if self.start is None:
            require(not any(self.state.values()), "release actions before starting")
            self.start = stamp
            return
        self.stop = stamp
        for name in self.mapping.names:
            self.transition(stamp, name, False)

    def record(self):
        return self.mapping.record(self.events)
