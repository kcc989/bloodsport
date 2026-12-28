"""Register application hooks when copying the SDK's two browser examples."""
from pathlib import Path
import json
import shutil


def install(source, web, physics):
    html = (source / "index.html").read_text()

    def replace(old, new, count=1):
        nonlocal html
        if html.count(old) != count:
            raise ValueError(f"host example changed at {old!r}")
        html = html.replace(old, new)

    anchor = '<script type="module">'
    replace(anchor, anchor + '\nimport {register} from "./controls.js";')
    if physics:
        shutil.copy(Path(__file__).with_name("scene_hooks.txt"), web.parent / "app/inspection.blood")
        anchor = "    const events = [];"
        replace(anchor, """    const control = register({app,adapter,target,canvas,solver,ptr,
      clock:()=>({tick,held}), setClock:s=>{tick=s.tick; held=s.held;}});
""" + anchor)
        replace("Math.min(8, Math.floor(debt))", "control.steps(Math.min(8, Math.floor(debt)))")
        replace("requestAnimationFrame(frame)", "control.schedule(frame)", 3)
        snapshot = "launch.1.rapier.00160001"
        corpus = [dict(steps=8), dict(steps=4, key="Space"), dict(steps=1), dict(steps=6, click=True)]
    else:
        anchor = "  let pointer, request;"
        replace(anchor, anchor + """
  const control = register({app,adapter,target,canvas,
    pointer:() => pointer, resetPointer:value => { pointer = value; }});""")
        replace("requestAnimationFrame(pump)", "control.schedule(pump)")
        replace("  pump();", "  control.schedule(pump);")
        snapshot = "pointer.1"
        corpus = [dict(steps=1, move=[x,y]) for x,y in ((100,150), (320,200), (500,210))]
    (web / "index.html").write_text(html)
    shutil.copy(Path(__file__).with_name("host.js"), web / "controls.js")
    content = dict(schema="triangle.content.1", snapshot=snapshot, fields=dict(scale=1))
    (web / "content.json").write_text(json.dumps(content, indent=2) + "\n")
    corpus.append(dict(steps=1, content=dict(content, fields=dict(scale=.5))))
    capabilities = dict(rewind=dict(protocol="bloodsport.rewind.1", max_bytes=1048576)) if physics else {}
    capabilities["audit"] = dict(protocol="bloodsport.audit.1",
        inputs={f"sample{i}": command for i, command in enumerate(corpus)},
        invariants={"alignment": dict(stream="error", within=[0, .01]),
                    "extent": dict(stream="radius", within=[1, 200])})
    if physics:
        capabilities["search"] = dict(protocol="bloodsport.search.1", checkpoint=snapshot,
            actions={"wait": dict(steps=8), "short": dict(steps=4), "jump": dict(steps=8, key="Space")},
            initial=["wait"], legal="controls.legal", observe=["tick", "body.y", "body.vy"],
            choices=[dict(when=dict(stream="body.y", within=[0, .299]), names=["wait", "short", "jump"]),
                     dict(when=dict(stream="body.vy", within=[.1, 10]), names=["short", "wait"])],
            objectives=dict(ascent=[dict(stream="body.y", within=[1.5, 2.5]),
                                    dict(stream="body.vy", within=[1, 5])]))
    return dict(**capabilities, diagnosis=dict(protocol="bloodsport.host-diagnosis.1", snapshot=snapshot,
                               streams={name: "integer" if name in ("tick", "frame", "generation") else "number"
                                        for name in ("tick", "frame", "generation", "x", "y", "radius", "error")}),
                inspector=dict(protocol="bloodsport.inspector.1", tunables=["scale"],
                               observations=["frame", "radius", "x", "y"], reload=True),
                reload=dict(schema=content["schema"], snapshot=snapshot, fields=dict(scale="number"),
                       bounds=dict(scale=[.25, 1.25])),
                explorer=dict(protocol="bloodsport.browser.1", corpus=corpus,
                              native="launch.v1" if physics else "pointer.v1",
                              coordinates=["x", "y", "radius", "error"],
                              ranges=dict(error=[0, .01], radius=[1, 200], x=[0,640], y=[0,400]),
                              tick="tick", frame="frame"))
