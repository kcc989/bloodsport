"""Run from check.sh in its disposable workspace. Only synthetic data is selected."""
if not __debug__:
    raise SystemExit("Platform checks require assertions. Remove -O and unset PYTHONOPTIMIZE.")

from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import select
import subprocess
import time
from threading import Thread

from playwright.sync_api import sync_playwright


path = Path("selected.bin").resolve()
old = b"A" * 131072


def response(pipe):
    # A readable pipe can contain a partial line from a stalled worker.
    deadline = time.monotonic() + 10
    line = bytearray()
    while len(line) < 128:
        remaining = deadline - time.monotonic()
        if remaining <= 0 or not select.select([pipe], [], [], remaining)[0]:
            raise TimeoutError(f"Incomplete native response: {line!r}")
        byte = os.read(pipe.fileno(), 1)
        if not byte:
            raise EOFError(f"Native probe closed mid-response: {line!r}")
        if byte == b"\n":
            return bytes(line)
        line.extend(byte)
    raise ValueError("Oversized native response")


def rewrite(payload):
    # Distinct modification times even on filesystems with coarse resolution.
    when = path.stat().st_mtime_ns + 5_000_000_000
    path.write_bytes(payload)
    os.utime(path, ns=(when, when))


def native(mode, initial, replacement):
    path.write_bytes(initial)
    with subprocess.Popen(["./read"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE) as reader:
        try:
            if response(reader.stderr) != b"staged":
                raise RuntimeError("Missing staging barrier")
            if mode == "rename":
                new = path.with_suffix(".new")
                new.write_bytes(replacement)
                new.replace(path)
            else:
                rewrite(replacement)
            data, errors = reader.communicate(b"", timeout=10)
            assert reader.returncode == 0, errors
            assert data == (initial if mode == "rename" else replacement), mode
            print("Native", mode, len(data), "bytes")
        finally:
            if reader.poll() is None:
                reader.kill()


native("overwrite", old, b"B" * len(old))
native("grow", old, old + b"C")
native("truncate", old, b"D" * 73)
native("final chunk", b"E"*4096, b"F"*4096)
native("rename", old, b"G" * len(old))

# One byte on stdin explicitly triggers one poll. Preserve size and mtime
# across differing revisions so metadata alone cannot satisfy the test.
expected = [[1,1,49], [0,1,49], [1,2,50], [-1,2,50], [-9,2,50], [-3,2,50],
            [0,2,50], [1,3,49]]
tuning = Path("tuning.txt")
with subprocess.Popen(["./poller-cli"], stdin=subprocess.PIPE, stderr=subprocess.PIPE,
                      bufsize=0) as app:
    try:
        for i, text in enumerate([b"1\n", b"1\n", b"2\n", b"?", b"too large", None, b"2\n", b"1\n"]):
            if text is None:
                tuning.unlink()
            else:
                output = tuning.with_suffix(".new") if i == 7 else tuning
                output.write_bytes(text)
                os.utime(output, (1700000000, 1700000000))
                if output != tuning:
                    output.replace(tuning)
            app.stdin.write(b".")
            result = list(map(int, response(app.stderr).split()))
            assert result == expected[i], (i, result)
        app.stdin.close()
        if app.wait(timeout=5) != 0:
            raise RuntimeError(f"Native probe exited with {app.returncode}")
    finally:
        if app.poll() is None:
            app.kill()
print("Native tuning revisions", expected)

# Use a real path-backed File rather than a memory-backed Blob. Chromium can
# refuse a later slice without identifying which OS condition caused failure.
public = Path("public")
public.mkdir()
public.joinpath("tuning.wasm").write_bytes(Path("tuning.wasm").read_bytes())
public.joinpath("reload.js").write_bytes(Path(__file__).with_name("reload.js").read_bytes())
public.joinpath("host.js").write_bytes(Path("host.js").read_bytes())
public.joinpath("index.html").write_text('<input type="file">')
handler = partial(SimpleHTTPRequestHandler, directory=str(public))
path.write_bytes(old)
with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server, sync_playwright() as pw:
    Thread(target=server.serve_forever, daemon=True).start()
    browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM"))
    try:
        page = browser.new_page()
        page.goto(f"http://127.0.0.1:{server.server_port}/")
        rows = page.evaluate('async () => (await import("./reload.js")).probe()')
        assert rows == expected + [[1,4,51],[-5,4,51],[-8,4,51],[-6,4,51],[-4,4,51]], rows
        print("Chromium tuning parity, stale, cancelled, unsupported and denied passed")
        field = page.locator("input")
        field.set_input_files(str(path))
        assert page.evaluate("""async () => {
          const {startSelected} = await import("./host.js");
          window.reader = startSelected(document.querySelector("input").files[0], 262144);
          const chunk = await reader.next();
          return chunk.status === 65536 && chunk.bytes.every(b => b === 65);
        }""")
        rewrite(b"B" * len(old))
        assert page.evaluate("""async () => {
          const failure = await reader.next();
          const again = await reader.next();
          reader.close();
          return failure.status < 0 && !failure.bytes && again.status === failure.status &&
                 (await reader.next()).status === -5;
        }""")
        field.set_input_files([])
        field.set_input_files(str(path))
        assert page.evaluate("""async () => {
          const {readSelected} = await import("./host.js");
          const fresh = await readSelected(document.querySelector("input").files[0], 262144);
          return fresh.status === 131072 && fresh.bytes.every(b => b === 66);
        }""")
        print("Chromium rejected the stale File and read the fresh selection")
        assert page.evaluate("""async () => {
          const {startSelectedAt} = await import("./host.js");
          const file = document.querySelector("input").files[0];
          const size = file.size;
          for (const [limit,start,expected] of [[size,size,0],[size,size+1,-14],
              [size,-1,-14],[size,1.5,-14],[size,2**53,-14],[size-1,size,-9]]) {
            const stream = startSelectedAt(file,limit,start);
            if ((await stream.next()).status !== expected) return false;
            stream.close();
          }
          const stream = startSelectedAt(file,size,size-7);
          const tail = await stream.next();
          if (tail.status !== 7 || !tail.bytes.every(b=>b===66) ||
              (await stream.next()).status !== 0) return false;
          stream.close();
          const cancelled = startSelectedAt(file,size,3);
          const pending = cancelled.next();
          cancelled.cancel();
          const status = (await pending).status;
          cancelled.close();
          return status === -8 && (await cancelled.next()).status === -5;
        }""")
        print("Browser offset, whole-file budget, EOF and cancellation passed")
    finally:
        browser.close()
        server.shutdown()
