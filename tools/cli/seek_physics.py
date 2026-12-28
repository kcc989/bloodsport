"""Local native launch adapter. Only registered public measurements leave the host."""
import base64
import json
import socket
import subprocess
import sys
import time

from adapters import canonical
import replay_host
import rewind
import scenarios
import seek


class Host:
    def __init__(self, build, config):
        self.build = build
        self.config = config
        self.rule = config["search"]
        key = rewind.identity(build, "native", config)
        self.identity = key["host_sha256"]
        if self.rule["checkpoint"] != key["snapshot"]:
            raise ValueError("incompatible launch checkpoint schema")
        rewind.validate(list(self.rule["actions"].values()))
        self.worker = None
        self.count = 0

    def close(self):
        if self.worker:
            self.channel.close()
            try:
                if self.worker.wait(timeout=3):
                    raise ValueError("physics worker failed")
            except subprocess.TimeoutExpired:
                self.worker.kill()
                self.worker.wait()
                raise ValueError("physics worker timed out") from None
            finally:
                self.worker = None

    def request(self, data, batch):
        command = [sys.executable, "-I", rewind.DRIVER]
        payload = canonical(data).encode() + b"\n"
        if not batch:
            self.count += 1
            try:
                return json.loads(subprocess.check_output(command, cwd=self.build, input=payload, timeout=3))
            except subprocess.TimeoutExpired:
                raise ValueError("physics trial timed out") from None
        if not self.worker:
            self.channel, child = socket.socketpair()
            with child:
                self.worker = subprocess.Popen(command + ["--local-batch"], cwd=self.build,
                                               stdin=child, stdout=child)
            self.count += 1
        deadline = time.monotonic() + 3
        self.channel.settimeout(3)
        self.channel.sendall(payload)
        response = bytearray()
        while not response.endswith(b"\n"):
            self.channel.settimeout(max(0, deadline - time.monotonic()))
            chunk = self.channel.recv(65536)
            if not chunk or len(response) + len(chunk) > 2**21:
                raise ValueError("invalid physics worker response")
            response.extend(chunk)
        return json.loads(response)

    def execute(self, path, prior, save, goals):
        commands = [self.rule["actions"][a] for a in path]
        start = len(path)-1 if prior else 0
        request = dict(library=str(self.build / "libscene.so"), abi="launch.v1", motion=True,
                       observe=self.rule["observe"], commands=commands, surfaces=[[576, 220]]*len(path), saved=prior,
                       restore_at=start if prior else None, save_at=len(path) if save else None)
        result = self.request(request, save)
        saved = None
        if save:
            saved = result["checkpoint"]
            if (saved["snapshot"] != self.rule["checkpoint"] or saved["frames"] != len(path)
                    or saved["tick"] != sum(c["steps"] for c in commands)
                    or not 0 < len(base64.b64decode(saved["data"], validate=True)) <= rewind.LIMIT):
                raise ValueError("invalid launch checkpoint")
            result = result["rows"]
        rows = []
        for i, row in enumerate(result, start):
            streams = [dict(stream=k, kind="event", tick=i, value=row[k]) for k in self.rule["observe"]]
            tick = dict(tick=i, streams=streams)
            names = self.rule["initial"]
            for choice in self.rule["choices"]:
                case = dict(inputs=[None], expect=[dict(choice["when"], tick=0)])
                if scenarios.evaluate(case, self.config["trace_schema"], dict(ticks=[tick]))[0]["pass"]:
                    names = choice["names"]
                    break
            streams.append(dict(stream=self.rule["legal"], kind="event", tick=i, value=names))
            scenarios.validate_tick(self.config["trace_schema"], tick)
            rows.append(seek.project(self.config, self.rule, goals, tick))
        return rows, None, saved


def run(args, config):
    if (not args.build or config.get("explorer", {}).get("native") != "launch.v1"
            or not config["solver"] or "search" not in config or args.capture):
        raise ValueError("expected a registered launch project and native --build without capture")
    build = args.build.resolve(strict=True)
    rule = config["search"]
    fields = {**config["diagnosis"]["streams"], **{"body."+k: "number" for k in replay_host.CHANNELS}}
    streams = {k: dict(kind="event", per_tick=True, type=fields[k]) for k in rule["observe"]}
    streams[rule["legal"]] = dict(kind="event", per_tick=True, type="array")
    config["trace_schema"] = dict(id="launch.public.1", streams=streams)
    scenarios.validate_schema(config["trace_schema"])
    seek.contract(config, args.objective)
    if type(rule["choices"]) is not list or len(rule["choices"]) > 32:
        raise ValueError("expected at most 32 legal action rules")
    for choice in rule["choices"]:
        seek.legal(choice["names"], rule)
        if choice["when"]["stream"] not in rule["observe"] or "tick" in choice["when"]:
            raise ValueError("legal action rules require public observations")
        scenarios.validate_assertion(dict(choice["when"], tick=0), dict(inputs=[0]), config["trace_schema"])
    host = Host(build, config)
    try:
        seek.run(args, config, build / "libscene.so", host)
    finally:
        host.close()
