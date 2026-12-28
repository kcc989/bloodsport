"""Run a paired Linux and Chromium streaming probe in an installed project."""
import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import re
from threading import Thread
from playwright.sync_api import sync_playwright
from run import ROOT, CRC, FILES, simulate, inspect_trace

DIST = "node_modules/@recast-navigation"
IMPORTS = {
    "recast-navigation": "/core", "@recast-navigation/core": "/core",
    "@recast-navigation/generators": "/generators", "@recast-navigation/wasm": "/wasm",
}
MODULES = {
    "/core": f"{DIST}/core/dist/index.mjs",
    "/generators": f"{DIST}/generators/dist/index.mjs",
    "/wasm": f"{DIST}/wasm/dist/recast-navigation.wasm-compat.js",
    **{"/"+name: name for name in ("trip.mjs", "host.mjs", "recipe.mjs", "recipe-generator.mjs")},
}


class Server(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, data, mime="application/octet-stream", status=200, content_range=None):
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(data)))
        if content_range:
            self.send_header("Content-Range", content_range)
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path == "/":
            header = '<script type="importmap">'+json.dumps(dict(imports=IMPORTS))+'</script>'
            self.reply(header.encode(), "text/html")
        elif self.path in MODULES:
            self.reply((ROOT/"web"/MODULES[self.path]).read_bytes(), "text/javascript")
        elif self.path in ("/trip.wasm", "/solver.wasm"):
            self.reply((ROOT/"web"/self.path[1:]).read_bytes(), "application/wasm")
        elif self.path == "/manifest.json":
            self.reply(json.dumps(list(CRC)).encode(), "application/json")
        elif re.fullmatch(r"/[0-4][.]bsc", self.path):
            pos = int(self.path[1])*140
            self.reply(FILES[pos:pos+140])
        elif self.path == "/normal.txt":
            self.reply((ROOT/"normal.txt").read_bytes())
        elif self.path in ("/pace/ok", "/pace/corrupt", "/pace/malformed", "/pace/missing"):
            match = re.fullmatch(r"bytes=([0-7])-([0-7])", self.headers.get("Range", ""))
            if not match or match[1] > match[2]:
                self.send_error(416)
                return
            start, end = map(int, match.groups())
            if end == 7 and self.path.endswith("missing"):
                self.send_error(404)
                return
            payload = b"speed=9\n" if self.path.endswith("corrupt") else (ROOT/"express.txt").read_bytes()
            receipt = "bytes 0-7/9" if end == 7 and self.path.endswith("malformed") else f"bytes {start}-{end}/8"
            self.reply(payload[start:end+1], status=206, content_range=receipt)
        else:
            self.send_error(404)


def probe(page, count, concurrent):
    page.evaluate("async()=>{ window.trip=await (await import('/trip.mjs')).create() }")
    cdp = page.context.new_cdp_session(page)

    def run(**options):
        return page.evaluate("options=>trip.run(options)", options)

    def measure(trips):
        page.evaluate("performance.clearResourceTimings()")
        cdp.send("HeapProfiler.collectGarbage")
        heap = cdp.send("Runtime.getHeapUsage")
        return dict(completed=trips, wasm_bytes=page.evaluate("trip.memory()"),
                    js_bytes=heap["usedSize"], backing_bytes=heap.get("backingStorageSize"))

    if concurrent:
        try:
            return paired(page, run, measure, concurrent)
        finally:
            page.evaluate("trip.close()")
            cdp.detach()

    first, second = [(ROOT/name).read_bytes() for name in ("normal.txt", "express.txt")]
    reports = {}
    try:
        cases = [("ok", 2, 2), ("slow", 1, 4), ("corrupt", 2, 2),
                 ("malformed", 2, 2), ("missing", 2, 2)]
        cases.extend(("ok", 2, i) for i in range(1, 9) if i != 2)
        for mode, chunk, steps in cases:
            label = f"substeps_{steps}" if mode == "ok" and steps != 2 else mode
            valid = mode in {"ok", "slow"}
            result = run(pace="ok" if valid else mode, chunk=chunk, steps=steps)
            n, raw = simulate(first, second if valid else b"speed=9\n", chunk=chunk, substeps=steps)
            data = bytes(page.evaluate("n=>trip.trace(n)", result["ticks"]))
            rows, stats = inspect_trace(result["ticks"], data, chunk, valid)
            assert (n, raw) == (result["ticks"], data), f"trace mismatch for {label}"
            assert result["tiles"] == 8 and result["peakCache"] > 0
            assert result["digest"] == stats["trace_sha256"]
            expected = [[1, 0, 0, chunk, 206, True]] + [
                [2, 40+i//chunk, i, chunk, 206, True] for i in range(0, 8, chunk)]
            if mode in {"missing", "malformed"}:
                expected[-1][-2:] = [404 if mode == "missing" else 206, False]
            assert result["receipts"] == expected
            reports[label] = dict(
                stats, substeps=steps, receipts=result["receipts"], peak_cache_bytes=result["peakCache"],
                supported_swaps=sum(row[6] == 1 and row[7] == 4 for row in rows),
                below_deck_mm=max(0, 250-min(row[1] for row in rows)*1000),
                clearance_mm=max(0, max(row[1] for row in rows)*1000-250))
            if mode == "ok":
                assert reports[label]["supported_swaps"] == 6
            if label == "ok":
                baseline = result
        assert run(stale=True)["ticks"] == -19
        assert run(damage=True)["ticks"] == -18
        refused = run(changes=1)
        assert refused["ticks"] == -4 and refused["tiles"] == 2
        assert run() == baseline
        samples = [measure(0)]
        for start in range(0, count, 25):
            end = min(start+25, count)
            # Keep one JS execution per batch to bound automation overhead.
            page.evaluate("""async ({start, end, baseline, refused}) => {
                for (let i=start+1; i<=end; i++) {
                    const valid=await trip.run();
                    if (JSON.stringify(valid)!==JSON.stringify(baseline)) throw Error("trip "+i);
                    if (i%10===0 && JSON.stringify(await trip.run({changes:1}))!==JSON.stringify(refused))
                        throw Error("rollback "+i);
                }
            }""", dict(start=start, end=end, baseline=baseline, refused=refused))
            samples.append(measure(end))
        assert all(sample["wasm_bytes"] == samples[0]["wasm_bytes"] for sample in samples)
        return dict(browser=page.context.browser.version, cases=reports, memory=samples,
                    soak_trips=count, soak_refusals=count//10, soak_ticks=count*baseline["ticks"])
    finally:
        page.evaluate("trip.close()")
        cdp.detach()


def paired(page, run, measure, count):
    from overlap import MODES, benchmark, check_marks, inspect_overlap

    reference = benchmark(count)
    cases = {}
    for mode in MODES:
        outcome = run(overlap=True, pace=mode)
        data = bytes(page.evaluate("n=>trip.trace(n)", outcome["ticks"]))
        case = inspect_overlap(mode, outcome["ticks"], data, outcome["marks"])
        assert case["trace_sha256"] == reference["cases"][mode]["trace_sha256"] == outcome["digest"]
        cases[mode] = case
    samples = [measure(0)]
    expirations = 0
    durations, yields = [], []
    for i in range(1, count+1):
        mode = MODES[(i-1)%len(MODES)]
        outcome = run(overlap=True, pace=mode)
        expired = check_marks(mode, outcome["marks"], measured=True)
        expirations += expired
        target = "late" if expired else mode
        assert outcome["digest"] == cases[target]["trace_sha256"]
        assert outcome["tiles"] == 8
        yields.append(outcome["yieldMs"])
        durations.append(outcome["tripMs"])
        if i%25 == 0 or i == count:
            samples.append(measure(i))
    assert all(m["wasm_bytes"] == samples[0]["wasm_bytes"] for m in samples)
    return dict(browser=page.context.browser.version, native=reference,
                chromium=dict(cases=cases, memory=samples, trips=count, expirations=expirations,
                              yield_p95_ms=sorted(yields)[(95*count-1)//100],
                              trip_p95_ms=sorted(durations)[(95*count-1)//100]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--overlap", type=int, help="paired nonblocking trips per host")
    group.add_argument("--soak", type=int, default=0, help="additional trips in one browser instance")
    args = parser.parse_args()
    if not __debug__ or not 0 <= args.soak <= 1000:
        parser.error("enable assertions and choose 0–1000 additional trips")
    if args.overlap is not None and not 1 <= args.overlap <= 1000:
        parser.error("choose 1–1000 overlapping trips")
    with ThreadingHTTPServer(("127.0.0.1",0),Server) as server, sync_playwright() as pw:
        Thread(target=server.serve_forever,daemon=True).start()
        try:
            browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM","/usr/bin/chromium"))
            page = browser.new_page()
            page.goto(f"http://127.0.0.1:{server.server_port}/")
            print(json.dumps(probe(page, args.soak, args.overlap), indent=2))
            browser.close()
        finally:
            server.shutdown()


if __name__ == "__main__":
    main()
