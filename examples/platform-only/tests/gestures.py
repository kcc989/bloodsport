"""Real Chromium wheel/tap plus deterministic DOM cases and shared BSIR playback."""
if not __debug__:
    raise SystemExit("Platform checks require assertions. Remove -O and unset PYTHONOPTIMIZE.")

import subprocess


def verify_gestures(browser, url, proof):
    page = browser.new_page(has_touch=True, is_mobile=True, viewport={"width": 390, "height": 700})
    page.goto(url)
    page.wait_for_selector("#record:visible")
    page.evaluate("""async () => {
        const {attach, capabilities, viewport} = await import("./host.js");
        const el = document.createElement("canvas");
        el.tabIndex = 0;
        el.style = "position:fixed;inset:0;width:200px;height:200px;touch-action:none";
        document.body.appendChild(el);
        const caps = capabilities(el), v = viewport();
        if (!caps.touch || !caps.wheel || !caps.maxTouchPoints || !v.visual ||
            !caps.visualViewport || v.width !== 390 || v.height <= 0) throw Error("Viewport");
        const events = [];
        el.focus();
        const detach = attach(el, event => events.push(event));
        window.probe = {el, events, detach};
    }""")
    page.mouse.move(50, 50)
    page.mouse.wheel(0, 16)
    page.wait_for_function("() => probe.events.some(e => e.kind === 24)", timeout=4000)
    page.touchscreen.tap(60, 60)
    page.wait_for_function("() => probe.events.some(e => e.kind === 13)", timeout=4000)
    result = page.evaluate("""async () => {
        const {el, events, detach} = probe;
        const wheel = (deltaMode, ctrlKey=false) => el.dispatchEvent(new WheelEvent("wheel",
            {deltaMode, deltaY: -0.5, deltaX: 1.25, ctrlKey}));
        const touch = (type,pointerId) => el.dispatchEvent(new PointerEvent(type,
            {pointerId,pointerType:"touch",clientX:50,clientY:60}));
        wheel(1); wheel(2); wheel(0,true);
        touch("pointerdown",12); touch("pointerdown",13);
        touch("pointermove",12); touch("pointercancel",12); touch("pointerup",12);
        el.blur(); wheel(1); el.focus();
        touch("pointerdown",14); touch("lostpointercapture",14);
        detach();
        const n = events.length;
        wheel(1); touch("pointerdown",15);
        if (events.length !== n) throw Error("detached");
        const {instance} = await WebAssembly.instantiateStreaming(fetch("./button.wasm"));
        const app = instance.exports, p = app.blood_alloc(4144,16);
        if (!p) throw Error("allocation");
        try {
            let used = app.bs_web_record_begin(p,4096);
            // Tied timestamps make insertion order observable.
            for (const e of events) {
                used = app.bs_web_record_append(p,4096,1,e.kind,e.a,e.b,BigInt(e.device),9n);
                if (used < 0) throw Error("append");
            }
            for (const source of [1,2])
                used = app.bs_web_record_append(p,4096,source,27,-128,-320,0n,10n);
            const replay = time => {
                if (app.bs_web_record_gestures(p,used,1,time,p+4096,11)!==1) throw Error("decode");
                return Array.from(new Int32Array(app.memory.buffer,p+4096,11));
            };
            const all = replay(10n);
            if (replay(8n).some(Boolean) || replay(9n)[7] || replay(10n).join() !== all.join())
                throw Error("seek");
            return {all, data:Array.from(new Uint8Array(app.memory.buffer,p,used))};
        } finally { app.blood_free(p,4144); }
    }""")
    page.close()
    assert result["all"] == [0, 4096, 320, -128, 320, -128, -128, -320, 4, 1, 3], result["all"]
    native = subprocess.run([proof, "gestures"], input=bytes(result["data"]), capture_output=True, check=True)
    assert list(map(int, native.stdout.split(b","))) == result["all"]
    print("Mobile viewport, wheel units, multi-touch cancellation, WASM/native seek parity passed")

    import struct
    # Switch contexts on first contact. An unrelated cancellation keeps it held.
    profile = [(24, 0), (11, 7), (11, 8), (28, 8), (24, 0), (28, 7), (24, 0),
               (11, 9), (24, 0), (4, 0), (24, 0), (27, 0)]
    wire = struct.pack("<4sIII", b"BSIR", 65536, len(profile), 0)
    wire += b"".join(struct.pack("<QQIIii", 42, device, 1, kind, 0, 256) for kind, device in profile)
    actions = subprocess.run([proof, "actions"], input=wire, capture_output=True, check=True)
    assert actions.stdout.decode().strip() == "Normal 3 · Modified 2"
