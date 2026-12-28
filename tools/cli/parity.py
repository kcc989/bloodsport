"""Hash JSON values and find their first difference."""
import hashlib

from adapters import canonical

FORMAT = "bloodsport.samples.v1"


def sha(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()


def difference(a, b, tolerance, path=()):
    if type(a) is type(b):
        if isinstance(a, dict):
            for key in sorted(a.keys() | b.keys()):
                if key not in a or key not in b:
                    return dict(path=path+(key,), missing="baseline" if key not in a else "candidate")
                mismatch = difference(a[key], b[key], tolerance, path+(key,))
                if mismatch:
                    return mismatch
            return None
        if isinstance(a, list):
            for i, (x, y) in enumerate(zip(a, b)):
                mismatch = difference(x, y, tolerance, path+(i,))
                if mismatch:
                    return mismatch
            if len(a) == len(b):
                return None
            return dict(path=path, baseline_length=len(a), candidate_length=len(b))
        if type(a) is float and tolerance > 0 and abs(a-b) <= tolerance:
            return None
        if canonical(a) == canonical(b):
            return None
    return dict(path=path, baseline=a, candidate=b)
