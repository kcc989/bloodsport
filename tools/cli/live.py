"""Local stdio inspector. Only fixed calls into the explicitly opted-in host."""
import json
import math
import os
import re
import sys
from urllib.parse import unquote, urlsplit

import adapters
import portable

ORIGIN = "http://127.0.0.1"
PROTOCOL = "bloodsport.inspector.1"
LIMIT = 65536


def number(value):
    return type(value) in (int, float) and abs(value) <= 2**53-1 and math.isfinite(value)


def validate(config, args):
    spec, rule = config["inspector"], config["reload"]
    if (spec["protocol"] != PROTOCOL or not rule["schema"] or not rule["snapshot"]
            or not all(isinstance(rule[k], str) for k in ("schema", "snapshot"))):
        raise ValueError("invalid inspector version or content contract")
    for key in ("tunables", "observations"):
        names = spec[key]
        if (not isinstance(names, list) or not 1 <= len(names) <= 64 or len(set(names)) != len(names)
                or any(not re.fullmatch(r"[A-Za-z][A-Za-z0-9_.-]{0,63}", name)
                       or name in ("constructor", "prototype") for name in names)):
            raise ValueError("expected unique registered field names")
    if set(spec["tunables"]) != set(rule["fields"]) or rule["bounds"].keys() != rule["fields"].keys():
        raise ValueError("inspector requires explicitly registered numeric content")
    for name in spec["tunables"]:
        lo, hi = rule["bounds"][name]
        if (rule["fields"][name] not in ("integer", "number")
                or not number(lo) or not number(hi) or lo > hi):
            raise ValueError("expected finite tunable bounds")
    if args.allow_reload and spec.get("reload") is not True:
        raise ValueError("application did not register reload")


def content(data, rule):
    if (type(data) is not dict or set(data) != {"schema", "snapshot", "fields"}
            or data["schema"] != rule["schema"] or data["snapshot"] != rule["snapshot"]):
        raise ValueError("incompatible content or snapshot schema")
    fields = data["fields"]
    if type(fields) is not dict or fields.keys() != rule["fields"].keys():
        raise ValueError("unregistered content fields")
    for key, value in fields.items():
        lo, hi = rule["bounds"][key]
        if (not number(value) or not lo <= value <= hi
                or rule["fields"][key] == "integer" and type(value) is not int):
            raise ValueError("invalid tunable type or bounds")
    return data


def read(page, spec, rule):
    handle = page.wait_for_function("() => window.bloodsportInspector?.read()", timeout=5000)
    try:
        data = handle.json_value()
    finally:
        handle.dispose()
    value = content({k: data[k] for k in ("schema", "snapshot", "fields")}, rule)
    rev = data["revision"]
    observations = {k: data["observations"][k] for k in spec["observations"]}
    if (type(rev) is not int or not 0 <= rev < 2**53
            or not all(number(v) for v in observations.values())):
        raise ValueError("invalid host response")
    return dict(value, revision=rev, observations=observations)


def edit(request, args, folder, state, rule):
    op = request["op"]
    if op == "set" and args.allow_tuning:
        if set(request) != {"op", "revision", "fields"} or not isinstance(request["fields"], dict):
            raise ValueError("expected a tunable patch and revision")
        if not request["fields"] or not request["fields"].keys() <= rule["fields"].keys():
            raise ValueError("unregistered tunable")
        data = dict(schema=rule["schema"], snapshot=rule["snapshot"],
                    fields={**state["fields"], **request["fields"]})
    elif op == "reload" and args.allow_reload:
        if set(request) != {"op", "revision"}:
            raise ValueError("reload takes only a revision")
        path = folder / "web/content.json"
        if path.resolve() != path or not path.is_file() or path.stat().st_size > LIMIT:
            raise ValueError("expected a regular local content file up to 64 KiB")
        with path.open("rb") as file:
            raw = file.read(LIMIT+1)
        if len(raw) > LIMIT:
            raise ValueError("content exceeds 64 KiB")
        data = json.loads(raw)
    else:
        raise ValueError("unsupported or disabled operation")
    if type(request["revision"]) is not int or request["revision"] != state["revision"]:
        raise ValueError("stale or invalid revision")
    return content(data, rule)


def send(**message):
    print(adapters.canonical(message), flush=True)


def interact(page, args, folder, config):
    spec, rule = config["inspector"], config["reload"]
    state = read(page, spec, rule)
    send(ready=True, protocol=PROTOCOL, state=state, bounds=rule["bounds"],
         tuning=args.allow_tuning, reload=args.allow_reload)
    rejected = False
    while line := sys.stdin.buffer.readline(LIMIT+1):
        try:
            if len(line) > LIMIT:
                while line and not line.endswith(b"\n"):
                    line = sys.stdin.buffer.readline(LIMIT+1)
                raise ValueError("command exceeds 64 KiB")
            request = json.loads(line)
            state = read(page, spec, rule)
            if request == {"op": "get"}:
                send(ok=True, state=state)
                continue
            update = edit(request, args, folder, state, rule)
        except (ValueError, KeyError, TypeError, OSError) as exc:
            rejected = True
            send(ok=False, error=str(exc))
            continue
        ok = page.evaluate("([rev, data]) => window.bloodsportInspector.commit(rev, data)",
                           [state["revision"], update])
        if ok is not True:
            rejected = True
            send(ok=False, error="host declined edit")
            continue
        after = read(page, spec, rule)
        if after["fields"] != update["fields"] or after["revision"] != state["revision"] + 1:
            raise ValueError("commit unconfirmed, stopping inspector")
        send(ok=True, state=after)
    return int(rejected)


def route_local(route, site):
    # No HTTP listener. Fulfil only local GETs from the disposable public export.
    url = urlsplit(route.request.url)
    if (url.scheme, url.netloc, route.request.method) != ("http", "127.0.0.1", "GET"):
        return route.abort()
    path = (site / (unquote(url.path).lstrip("/") or "index.html")).resolve()
    if not path.is_relative_to(site) or not path.is_file():
        return route.abort()
    route.fulfill(path=path)


def run(args, folder, config, tmp):
    validate(config, args)
    from playwright.sync_api import sync_playwright, Error
    site = tmp / "web"
    portable.build(folder, config, site)
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM", "/usr/bin/chromium"),
                args=["--enable-unsafe-webgpu", "--enable-features=Vulkan", "--use-vulkan=swiftshader",
                      "--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
            ctx = browser.new_context(viewport={"width":640, "height":400},
                                      service_workers="block", accept_downloads=False)
            ctx.route("**/*", lambda route: route_local(route, site))
            page = ctx.new_page()
            write = args.allow_tuning or args.allow_reload
            page.add_init_script("window.__bloodsportLocalInspector = " + json.dumps(dict(write=write)))
            page.goto(ORIGIN + "/")
            code = interact(page, args, folder, config)
            browser.close()
    except Error as exc:
        raise ValueError("inspector unavailable or host disconnected, verify state before retry") from exc
    raise SystemExit(code)
