"""Inputs that a seed selects from a registered corpus. The Blood program has the same rule for `fuzz`."""
import hashlib


def generate(seed, case, count, corpus):
    for step in range(count):
        key = f"bloodsport.v1/{seed}/{case}/{step}".encode()
        index = int.from_bytes(hashlib.sha256(key).digest()[:8], "big") % len(corpus)
        yield corpus[index]
