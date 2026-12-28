"""Bounded local application transport for trusted Linux programs."""
from contextlib import contextmanager
import os
import selectors
import signal
import subprocess
import sys
import tempfile
import time

import diagnostics

DEFAULT_MS = 30000
OUTPUT = 64 << 20
LINE = 16 << 20
ERROR = 1 << 20


class Failure(ValueError):
    """Only fixed reasons and progress counters cross the diagnostic boundary."""

    def __init__(self, reason, details, message=None):
        self.reason = reason
        self.details = details
        diagnostics.note(reason, "Application trial failed.", **details)
        super().__init__(message or f"{reason} (last confirmed tick: {details['last_confirmed_tick']})")


class Progress:
    def __init__(self, timeout_ms, backend="native"):
        self.timeout_ms = timeout_ms
        self.backend = backend
        self.last = None
        self.stdout = self.stderr = 0

    def fail(self, reason, message=None, **extra):
        data = dict(backend=self.backend, timeout_ms=self.timeout_ms, last_confirmed_tick=self.last)
        if self.backend == "native":
            data.update(stdout_bytes=self.stdout, stderr_bytes=self.stderr)
        raise Failure(reason, {**data, **extra}, message) from None


def lines(proc, progress, limit):
    deadline = time.monotonic() + progress.timeout_ms / 1000
    pending = bytearray()

    def remaining():
        left = deadline - time.monotonic()
        if left <= 0:
            progress.fail("application_timeout")
        return min(left, .05)

    def exited():
        # Leave the leader unreaped until group cleanup. Its PID cannot be reused.
        return os.waitid(os.P_PID, proc.pid, os.WEXITED | os.WNOHANG | os.WNOWAIT)

    with selectors.DefaultSelector() as selector:
        selector.register(proc.stdout, selectors.EVENT_READ)
        selector.register(proc.stderr, selectors.EVENT_READ)
        while selector.get_map():
            events = selector.select(remaining())
            if not events and exited():
                # A descendant may still hold the pipe open. Drain queued bytes first.
                events = selector.select(0)
                if not events:
                    break
            for key, _ in events:
                chunk = os.read(key.fd, 65536)
                if not chunk:
                    selector.unregister(key.fileobj)
                    continue
                if key.fileobj is proc.stderr:
                    progress.stderr += len(chunk)
                    if progress.stderr > ERROR:
                        progress.fail("output_limit", channel="stderr", limit=ERROR)
                    continue
                progress.stdout += len(chunk)
                if progress.stdout > limit:
                    progress.fail("output_limit", channel="stdout", limit=limit)
                for part in chunk.splitlines(keepends=True):
                    pending.extend(part)
                    if len(pending) > LINE:
                        progress.fail("output_limit", channel="line", limit=LINE)
                    if pending.endswith(b"\n"):
                        remaining()
                        yield bytes(pending)
                        pending.clear()
    # EOF alone cannot establish successful exit.
    while not (status := exited()):
        time.sleep(min(.005, remaining()))
    if status.si_code != os.CLD_EXITED:
        progress.fail("application_crash", signal=status.si_status)
    if status.si_status:
        progress.fail("application_exit", exit_code=status.si_status)
    if pending:
        yield bytes(pending)


@contextmanager
def trial(argv, payload, cwd, progress, env=None, limit=OUTPUT):
    if not hasattr(os, "waitid") or not hasattr(os, "WNOWAIT") or not hasattr(os, "killpg"):
        raise diagnostics.failure("unsupported_capability", "bounded native trials require POSIX waitid and killpg")
    # File-backed input cannot block on the child's output pipes.
    with tempfile.TemporaryFile() as request:
        request.write(payload)
        request.seek(0)
        with subprocess.Popen(argv, cwd=cwd, env=env, stdin=request, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, start_new_session=True) as proc:
            stream = lines(proc, progress, limit)
            try:
                yield stream
            except Failure:
                raise
            except (ValueError, TypeError, KeyError, RecursionError, IndexError, OverflowError) as err:
                # Never echo arbitrary stream names, JSON, exceptions or child stderr.
                safe = {"restored state hash mismatch", "adapter rejected request",
                        "too many adapter ticks", "incomplete adapter trace", "invalid snapshot"}
                message = str(err) if str(err) in safe else "invalid stream from application"
                progress.fail("malformed_stream", message)
            finally:
                stream.close()
                # Only the new session's process group. Popen.__exit__ reaps its leader.
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                except PermissionError:
                    # macOS reports EPERM when only the unreaped leader remains.
                    if sys.platform != "darwin":
                        raise
