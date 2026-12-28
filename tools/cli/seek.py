"""Local named-action search. Policies receive public observations and legal names only."""
from collections import deque
from html import escape
import json
import hashlib
import time
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

import adapters
from adapters import canonical
from diagnose import digest, write
import parity
import scenarios
import timeline

FORMAT = "bloodsport.search.1"
POLICIES = ("first", "uniform", "breadth")


def legal(names, rule, initial=False):
    if (type(names) is not list or len(names) > 32 or initial and not names
            or any(type(n) is not str or n not in rule["actions"] for n in names)
            or len(names) != len(set(names))):
        raise ValueError("expected distinct registered legal action names")
    return names


def contract(config, objective):
    rule = config["search"]
    schema = config["trace_schema"]
    streams = schema["streams"]
    names = rule["observe"]
    if (rule["protocol"] != FORMAT or type(rule["actions"]) is not dict
            or not 1 <= len(rule["actions"]) <= 32 or len(canonical(rule)) > 65536
            or any(not re.fullmatch(r"[A-Za-z0-9_.-]{1,64}", n) for n in rule["actions"])
            or type(names) is not list or not 1 <= len(names) <= 32
            or any(n not in streams for n in names) or len(set(names)) != len(names)):
        raise ValueError("invalid search actions or public observations")
    legal(rule["initial"], rule, True)
    control = streams[rule["legal"]]
    if (not control.get("per_tick") or control["type"] != "array" or rule["legal"] in names):
        raise ValueError("register a separate per-tick legal action array")
    if type(rule["objectives"]) is not dict:
        raise ValueError("expected a named objective map")
    goals = rule["objectives"].get(objective)
    if type(goals) is not list or not 1 <= len(goals) <= 32:
        raise ValueError("select a registered nonempty objective")
    for goal in goals:
        if "tick" in goal or goal["stream"] not in names:
            raise ValueError("objectives require public observations without a tick")
        scenarios.validate_assertion(dict(goal, tick=0), dict(inputs=[0]), schema)
        kind = streams[goal["stream"]]["type"]
        if ("within" in goal and kind not in ("integer", "number")
                or any(type(v) not in scenarios.TYPES[kind] for v in goal.get("values", []))):
            raise ValueError("objective does not match registered observation type")
    return rule, goals


def project(config, rule, goals, tick):
    # Deliberately exclude snapshots, hashes, command payloads and unrelated streams.
    visible = [s for s in tick["streams"] if s["stream"] in rule["observe"]]
    choices = next(s["value"] for s in tick["streams"] if s["stream"] == rule["legal"])
    case = dict(inputs=[None], expect=[dict(goal, tick=0) for goal in goals])
    checks = scenarios.evaluate(case, config["trace_schema"], dict(ticks=[dict(streams=visible)]))
    public = dict(tick=tick["tick"], streams=visible, legal=legal(choices, rule),
                  reached=all(c["pass"] for c in checks))
    if len(canonical(public)) > 16384:
        raise ValueError("public step exceeds 16 KiB")
    return public


def play(binary, config, folder, rule, goals, actions, prior=None, save=False):
    start = len(actions)-1 if prior else 0
    commands = [rule["actions"][name] for name in actions]
    trace = stdio(binary, config, folder, commands, start, prior)
    saved = None
    if save:
        tick = trace["ticks"][-1]
        if tick["snapshot"]["schema"] != rule["checkpoint"]:
            raise ValueError("incompatible checkpoint schema")
        saved = {k: tick[k] for k in ("tick", "snapshot", "state_hash", "input_hash")}
    return [project(config, rule, goals, tick) for tick in trace["ticks"]], trace, saved


def stdio(binary, config, folder, commands, start=0, prior=None):
    env = os.environ.copy()
    env.pop("BLOODSPORT_PLAY_FRAMES", None)
    with tempfile.TemporaryFile() as file:
        try:
            subprocess.run([binary], input=adapters.request_bytes(commands, start, prior), stdout=file,
                           stderr=subprocess.DEVNULL, env=env, cwd=folder, timeout=3, check=True)
        except subprocess.TimeoutExpired:
            raise ValueError("action trial timed out") from None
        if file.tell() > 16 * 1024**2:
            raise ValueError("trial output exceeds 16 MiB")
        file.seek(0)
        trace = adapters.read_trace(file, config["name"], commands, start, prior,
                                    prior["snapshot"] if prior else None, None,
                                    config["trace_schema"])
    return trace


class Trials:
    """Runner-private saves. The search function receives only the public history."""
    def __init__(self, execute, checkpoint, identity):
        self.execute = execute
        self.checkpoint = checkpoint
        self.identity = identity
        self.entries = {}
        self.size = self.inputs = self.restores = 0

    def seal(self, path, data):
        return hashlib.sha256(canonical([self.identity, path]).encode() + data).digest()

    def __call__(self, path):
        prefix = []
        prior = None
        if self.checkpoint and len(path) > 1:
            prefix, data, seal = self.entries[tuple(path[:-1])]
            if self.seal(path[:-1], data) != seal:
                raise ValueError("changed branch checkpoint")
            prior = json.loads(data)
            self.restores += 1
        rows, _, saved = self.execute(path, prior, self.checkpoint)
        if len(rows) != len(path) - len(prefix):
            raise ValueError("invalid branch length")
        self.inputs += len(rows)
        history = prefix + rows
        if self.checkpoint:
            data = canonical(saved).encode()
            self.size += len(data)
            if not saved or len(data) > 2**21 or self.size > 16 * 1024**2:
                raise ValueError("missing or oversized branch checkpoint")
            self.entries[tuple(path)] = (history, data, self.seal(path, data))
        return history


def order(policy, seed, path, choices):
    if policy == "first":
        return choices[:1]
    ranked = sorted(choices, key=lambda name: (parity.sha([FORMAT, seed, path, name]), name))
    return ranked if policy == "breadth" else ranked[:1]


def send(**data):
    print(canonical(data), flush=True)


def search(policy, seed, initial, steps, budget, run, actions=None):
    pending = deque()
    trials = []
    chosen = None
    reason = "exhausted"

    def expand(path, history):
        nonlocal reason
        choices = history[-1]["legal"] if history else initial
        if policy == "interactive":
            send(event="choose", legal=choices, index=len(path))
            line = sys.stdin.buffer.readline(1025)
            if not line or len(line) > 1024:
                raise ValueError("expected one local action up to 1024 bytes")
            data = json.loads(line)
            if history and type(data) is dict and set(data) == {"stop"} and data["stop"] is True:
                reason = "commands"
                return
            if type(data) is not dict or set(data) != {"action"}:
                raise ValueError("send a single action name")
            names = [data["action"]]
        elif actions is not None:
            names = actions[len(path):len(path)+1]
        else:
            names = order(policy, seed, path, choices)
        for name in names:
            if type(name) is not str or name not in choices:
                raise ValueError(f"illegal action at input {len(path)}")
            pending.append((path + [name], history))

    expand([], [])
    while pending and len(trials) < budget:
        path, previous = pending.popleft()
        history = run(path)
        if canonical(history[:-1]) != canonical(previous):
            raise ValueError("public prefix changed when extended")
        current = history[-1]
        if policy == "interactive":
            send(event="observed", **current)
        trials.append(dict(actions=path, result=current))
        chosen = (path, history)
        if current["reached"]:
            reason = "objective"
            break
        if not current["legal"]:
            reason = "terminal"
        elif len(path) == steps:
            reason = "depth"
        elif actions is not None and len(path) == len(actions):
            reason = "commands"
        elif len(trials) < budget:
            expand(path, history)
    if (reason not in ("objective", "commands") and len(trials) == budget
            and (pending or len(path) < steps and current["legal"])):
        reason = "budget"
    if actions is not None and chosen[0] != actions:
        raise ValueError("commands continue past objective, terminal state or limit")
    return chosen, trials, reason


def replay_source(path):
    manifest = path / "manifest.json"
    if manifest.is_symlink() or manifest.stat().st_size > 65536:
        raise ValueError("expected bounded search manifest")
    hashes = json.loads(manifest.read_bytes())["files_sha256"]
    file = path / "trace.json"
    if file.is_symlink() or file.stat().st_size > 2**20 or digest(file) != hashes["trace.json"]:
        raise ValueError("changed public trace")
    trace = json.loads(file.read_bytes())
    if trace["format"] != FORMAT:
        raise ValueError("expected a public search recording")
    return trace


def index(report):
    title = escape(report["project"] + " / " + report["objective"])
    html = [timeline.HEADER, f"<h1>{title}</h1>",
            "<p>Paths count attempted histories and inputs count simulated steps"
            " across those paths, excluding final replay.</p>"]
    for row in report["results"]:
        i = row["index"]
        label = "Reached" if row["reached"] else "Missed"
        status = "pass" if row["reached"] else "fail"
        seed = "" if row["seed"] is None else f" · seed {row['seed']}"
        html.append(f'<article><h2>{escape(row["policy"])}{seed}</h2>'
                    f'<a class="{status}" href="{i}/timeline.html">{label} · {row["reason"]}</a>'
                    f'<p>{row["transitions"]} paths · {row["executed_inputs"]} inputs · '
                    f'{row["steps"]} steps replayed</p><code>{escape(" → ".join(row["actions"]))}</code></article>')
    return "\n".join(html)


def run(args, config, binary, host=None):
    rule, goals = contract(config, args.objective)
    if args.checkpoint and (type(rule.get("checkpoint")) is not str or not rule["checkpoint"]):
        raise ValueError("register a checkpoint schema before enabling restore")
    if args.output.exists() or args.output.is_symlink():
        raise ValueError("choose a new search output")
    if not 1 <= args.steps <= min(config.get("max_inputs", 32), 32) or not 1 <= args.budget <= 128:
        raise ValueError("expected 1..32 steps within app limit and 1..128 transitions")
    if args.capture and "indexed_frame" not in config:
        raise ValueError("capture requires an indexed_frame registration")
    expected = replay_source(args.replay) if args.replay else None
    actions = expected["inputs"] if expected is not None else None
    if args.actions:
        if args.actions.stat().st_size > 65536:
            raise ValueError("action file exceeds 64 KiB")
        actions = json.loads(args.actions.read_bytes())
    if args.replay or args.actions:
        if type(actions) is not list or not 1 <= len(actions) <= args.steps:
            raise ValueError("expected named commands within the step limit")
    if args.interactive or actions is not None:
        if args.seed or args.policy:
            raise ValueError("select either explicit control or policies")
        jobs = [("interactive" if args.interactive else "commands", None)]
    else:
        if len(args.policy or [None]) * len(args.seed or [None]) > 8:
            raise ValueError("expected at most 8 runs")
        jobs = [(p, s) for p in (args.policy or ["breadth"]) for s in (args.seed or [0])]
    if (len(jobs) > 8 or len(set(jobs)) != len(jobs) or len(jobs)*args.budget > 512
            or any(s is not None and not 0 <= s < 2**64 for _, s in jobs)):
        raise ValueError("expected up to 8 distinct policy/u64 seed pairs within 512 transitions")
    registration = parity.sha(dict(search=rule, schema=config["trace_schema"]))
    if args.interactive:
        send(event="ready", objective=args.objective, conditions=goals, limit=min(args.steps, args.budget))
    results, measurements = [], []
    build_hash = digest(binary)
    driver_hash = host.identity if host else digest(Path(__file__).with_name("adapters.py"))
    identity = [registration, build_hash, driver_hash]

    def execute(path, prior, save):
        if host:
            return host.execute(path, prior, save, goals)
        return play(binary, config, args.project, rule, goals, path, prior, save)

    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp)
        for i, (policy, seed) in enumerate(jobs):
            folder = out / str(i)
            folder.mkdir()
            trial = Trials(execute, args.checkpoint, identity)
            if host:
                host.count = 0
            started = time.perf_counter_ns()

            (path, history), trials, reason = search(policy, seed, rule["initial"], args.steps,
                                                    args.budget, trial, actions)
            if host:
                host.close()
            elapsed = time.perf_counter_ns() - started
            measurements.append(dict(index=i, elapsed_ns=elapsed, explored_paths=len(trials),
                                     distinct_public_steps=len({canonical(t["result"]) for t in trials}),
                                     processes=host.count if host else len(trials),
                                     restored=trial.restores, executed_inputs=trial.inputs))
            verified, raw, _ = execute(path, None, False)
            public = dict(format=FORMAT, example=config["name"], scenario=args.objective,
                          registration_sha256=registration, inputs=path, ticks=verified)
            if canonical(history) != canonical(verified) or expected is not None and canonical(expected) != canonical(public):
                raise ValueError("public replay differs from the recorded action path")
            if args.capture:
                import indexed
                indexed.capture(folder, raw, config["indexed_frame"])
            case = dict(inputs=path, expect=[dict(g, tick=len(path)-1) for g in goals])
            checks = scenarios.evaluate(case, config["trace_schema"], public)
            timeline.write(folder, public, case, checks)
            write(folder / "trace.json", public)
            write(folder / "trials.json", trials)
            write(folder / "actions.json", path)
            summary = dict(index=i, policy=policy, seed=seed, transitions=len(trials),
                           steps=len(path), reason=reason, reached=verified[-1]["reached"],
                           actions=path, executed_inputs=trial.inputs,
                           trace_sha256=digest(folder / "trace.json"), verified=True)
            write(folder / "manifest.json", dict(**summary,
                  files_sha256={p.name: digest(p) for p in folder.iterdir()}))
            results.append(summary)
        report = dict(format=FORMAT, project=config["name"], objective=args.objective, steps=args.steps,
                      budget=args.budget, binary_sha256=build_hash, registration_sha256=registration,
                      driver_sha256=driver_hash,
                      checkpoint=args.checkpoint, measurements=measurements,
                      results=results)
        write(out / "report.json", report)
        (out / "index.html").write_text(index(report))
        shutil.copytree(out, args.output)
    send(event="finished", **report)
    raise SystemExit(int(not any(r["reached"] for r in results)))
