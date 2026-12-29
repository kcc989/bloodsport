"""Hash JSON values as the commands do, for the tests."""
import hashlib

from adapters import canonical


def sha(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()
