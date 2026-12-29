"""The format and the hashes of saved traces."""
import json

FORMAT = "bloodsport.headless.v2"


def canonical(data):
    return json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False)


def valid_hash(value):
    return (isinstance(value, dict) and set(value) == {"hi", "lo"}
            and all(type(n) is int and 0 <= n < 2**64 for n in value.values()))
