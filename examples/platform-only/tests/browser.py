"""Run against proof.sh web with Playwright and Chromium installed."""
if not __debug__:
    raise SystemExit("Platform checks require assertions. Remove -O and unset PYTHONOPTIMIZE.")

import os
from playwright.sync_api import sync_playwright

with sync_playwright() as playwright:
    browser = playwright.chromium.launch(executable_path=os.getenv("CHROMIUM"))
    page = browser.new_page(has_touch=True)
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto("http://127.0.0.1:" + os.getenv("PORT", "8080"))

    def expect(value):
        page.get_by_text(value, exact=True).wait_for(timeout=4000)
        print(value)

    expect("Presses 0 · Releases 0")
    page.keyboard.down("Space")
    page.keyboard.down("Space")
    expect("Presses 1 · Releases 0")
    page.keyboard.up("Space")
    expect("Presses 1 · Releases 1")
    page.keyboard.press("Space")
    expect("Presses 2 · Releases 2")
    page.keyboard.down("Space")
    page.locator("h1").click()
    expect("Presses 3 · Releases 3")
    page.keyboard.up("Space")
    page.locator("canvas").click()
    def status(fragment):
        page.wait_for_function("s => document.querySelector('#status').textContent.includes(s)",
                               arg=fragment, timeout=4000)
        print(page.locator("#status").inner_text())

    status("Active")
    status("Queue p95 bin")
    status("Loop p95 bin")
    status("Controllers 0")
    # The browser cannot schedule a frame during this synchronous burst.
    page.locator("canvas").evaluate("""canvas => {
        for (let i = 0; i < 513; i++) {
            for (const type of ["keydown", "keyup"])
                canvas.dispatchEvent(new KeyboardEvent(type, {code:"Space"}));
        }
    }""")
    expect("Presses 516 · Releases 516")
    status("Early drains 4")
    page.keyboard.press("Space")
    expect("Presses 517 · Releases 517")
    page.keyboard.press("h")
    status("Hidden")
    page.keyboard.press("h")
    status("Visible")
    page.keyboard.press("f")
    status("Fullscreen")
    page.keyboard.press("f")
    status("Windowed")
    page.keyboard.press("l")
    status("Locked")
    page.mouse.move(50, 50)
    page.mouse.move(80, 75)
    page.wait_for_function("() => /Travel [1-9]/.test(document.querySelector('#status').textContent)")
    page.keyboard.press("u")
    status("Free")
    page.locator("canvas").tap()
    status("Touches 1")
    page.set_viewport_size({"width": 400, "height": 600})
    status("368×192")
    page.locator("h1").click()
    status("Paused")
    page.locator("canvas").click()
    status("Active")
    page.keyboard.press("l")
    status("Locked")
    page.keyboard.press("h")
    page.keyboard.press("Escape")
    expect("Stopped")
    page.wait_for_function("() => !document.pointerLockElement")
    page.keyboard.press("l")
    page.keyboard.press("Space")
    assert page.evaluate("!document.pointerLockElement")
    assert page.locator("canvas").evaluate("el => el.style.cursor") == ""
    expect("Stopped")
    page.evaluate("""async () => {
        const {attach, capabilities} = await import("./host.js");
        const el = document.querySelector("canvas");
        el.style.cursor = "crosshair";
        const host = attach(el, () => {});
        const words = host.metrics();
        const monitor = host.monitor();
        if (monitor.status !== 1 || monitor.words[0] !== -1 || monitor.words[2] !== screen.width ||
            monitor.words[6] !== screen.availHeight || host.monitor(0).status !== 0 ||
            host.monitor(-2).status !== -2) throw Error("Monitor capabilities");
        if (!capabilities(el).display || words.length !== 12 || words[0] !== -1 ||
            words[2] !== screen.width || words[5] !== el.clientWidth ||
            words[7] !== el.width || words[10]) throw Error("Bad display metrics");
        if (host.hideCursor(true) !== 1 || !host.metrics()[11]) throw Error("Cursor");
        host();
        host();
        if (el.style.cursor !== "crosshair" || host.metrics() !== null || host.monitor().status !== -1 ||
            host.hideCursor(false) !== -1 || await host.fullscreen(true) !== -1)
            throw Error("Detached display controls");
    }""")
    page.evaluate("""async () => {
        const {attach, Kind} = await import("./host.js");
        const el = document.querySelector("canvas");
        el.focus();
        const first = {index:0,id:"a",connected:true,mapping:"standard",axes:[],buttons:[{pressed:true}]};
        const second = {...first,index:3,id:"b"};
        let devices = [first,null,null,second], failure = "";
        Object.defineProperty(navigator,"getGamepads",{configurable:true,value(){
            if (failure) throw new DOMException("fixture",failure);
            return devices;
        }});
        const events = [], ids = new Uint32Array([77,77]);
        const host = attach(el,e=>{if (e.kind>=14 && e.kind<=18) events.push([e.kind,e.device])});
        const drop = gamepad => window.dispatchEvent(Object.assign(new Event("gamepaddisconnected"),{gamepad}));
        try {
            if (!host.pollPads() || host.controllers(ids.subarray(0,1))!==2 || ids[0]!==77)
                throw Error("Partial device list");
            devices[0] = {...first,id:"replacement"};
            host.pollPads();
            drop(first);
            if (host.controllers(ids)!==2 || ids.slice().sort().join()!=="0,3") throw Error("Stale disconnect");
            drop(second);
            devices[3] = null;
            if (host.controllers(ids)!==1 || ids[0]!==0) throw Error("Disconnected wrong pad");
            if (events.flat().join()!==[17,0,15,0,17,3,15,3,18,0,17,0,15,0,18,3].join())
                throw Error("Multi-pad events "+events);
            for (const [name,status] of [["InvalidStateError",-1],["NotAllowedError",-3]]) {
                failure = name;
                if (host.pollPads() || host.controllers(ids)!==status || events.at(-1).join()!=="18,0")
                    throw Error("Access transition "+name);
                failure = "";
                if (!host.pollPads() || host.controllers(ids)!==1) throw Error("Retry");
            }
            const screenProperty = Object.getOwnPropertyDescriptor(window,"screen");
            try {
                Object.defineProperty(window,"screen",{configurable:true,value:null});
                const words = host.metrics();
                if (host.monitor().status!==0 || words[2] || words[3] || words[7]!==el.width)
                    throw Error("Missing monitor lost framebuffer");
            } finally { Object.defineProperty(window,"screen",screenProperty); }
        } finally {
            host();
            delete navigator.getGamepads;
        }
        const count = events.length;
        drop(devices[0]);
        if (count!==events.length || host.pollPads() || host.controllers(ids)!==-4) throw Error("Late input");
    }""")
    page.evaluate("""async () => {
        const {attach, attachText, Kind} = await import("./host.js");
        const canvas = document.querySelector("canvas");
        canvas.focus();
        let blocked = false;
        const pad = {index:1, id:"virtual", connected:true, mapping:"standard",
                     axes:[0,0], buttons:[{pressed:true}]};
        Object.defineProperty(navigator, "getGamepads", {value() {
            if (blocked) throw new DOMException("blocked", "SecurityError");
            return [null, pad];
        }});
        const events = [];
        const host = attach(canvas, event => events.push(event.kind));
        const drop = () => window.dispatchEvent(Object.assign(
            new Event("gamepaddisconnected"), {gamepad:pad}));
        const ids = new Uint32Array(2);
        host.pollPads();
        if (host.controllers(ids.subarray(0,0)) !== 1 || host.controllers(ids) !== 1 ||
            ids[0] !== 1) throw Error("Controller enumeration");
        drop();
        if (host.controllers(ids) !== 0) throw Error("Stale controller");
        drop();
        host.pollPads();
        blocked = true;
        if (host.pollPads() || host.controllers(ids) !== -3) throw Error("Permission failure");
        blocked = false;
        host.pollPads();
        canvas.blur();
        if (host.controllers(ids) !== 0) throw Error("Blur retained controller");
        drop();
        if (host.pollPads() || host.controllers(ids) !== 0) throw Error("Unfocused poll");
        canvas.focus();
        pad.id = "replacement";
        host.pollPads();
        window.dispatchEvent(new Event("pagehide"));
        if (host.pollPads() || host.controllers(ids) !== 0) throw Error("Parked controller");
        drop();
        window.dispatchEvent(new Event("pageshow"));
        host.pollPads();
        if (host.controllers(ids) !== 1) throw Error("Resume enumeration");
        canvas.blur();
        host();
        if (host.controllers(ids) !== -4) throw Error("Detached controller list");
        drop();
        const cycle = [Kind.PadAdded, Kind.PadDown, Kind.PadRemoved];
        const expected = [Kind.Focus, ...cycle, ...cycle, ...cycle, Kind.Blur,
            Kind.Focus, ...cycle, Kind.Blur, Kind.Focus, Kind.Resize, ...cycle, Kind.Blur];
        if (events.join() !== expected.join()) throw Error("Pad lifecycle " + events);
        const field = document.createElement("textarea");
        document.body.append(field);
        window.editLog = [];
        window.stopText = attachText(field, e => editLog.push([e.kind,e.text]));
        field.focus();
    }""")
    session = page.context.new_cdp_session(page)
    session.send("Input.imeSetComposition", {"text":"に", "selectionStart":1, "selectionEnd":1})
    session.send("Input.imeSetComposition", {"text":"日本", "selectionStart":2, "selectionEnd":2})
    session.send("Input.insertText", {"text":"日本"})
    page.keyboard.type("a")
    page.keyboard.insert_text("🐾")
    log = page.evaluate("editLog")
    assert ["preedit", "に"] in log and ["preedit", "日本"] in log, log
    assert [s for k, s in log if k == "commit"] == ["日本", "a", "🐾"], log
    session.send("Input.imeSetComposition", {"text":"仮", "selectionStart":1, "selectionEnd":1})
    session.send("Input.imeSetComposition", {"text":"", "selectionStart":0, "selectionEnd":0})
    assert page.evaluate("editLog.at(-1)") == ["preedit", ""]
    page.evaluate("""()=>{
      const field=document.activeElement;
      field.setSelectionRange(2,5,"backward");
      const sel=stopText.selection();
      if(sel.anchor!==5 || sel.caret!==2 || sel.composing)throw Error("Direction");
      field.dispatchEvent(new CompositionEvent("compositionstart"));
      field.dispatchEvent(new CompositionEvent("compositionupdate",{data:"仮"}));
      if(!stopText.selection().composing)throw Error("Not composing");
      field.blur();
      field.dispatchEvent(new CompositionEvent("compositionend",{data:"late"}));
      if(stopText.selection()!==null || editLog.at(-1).join()!=="preedit,")throw Error("Blur");
      field.focus();
      field.dispatchEvent(new CompositionEvent("compositionstart"));
      Object.defineProperty(document,"hidden",{value:true,configurable:true});
      document.dispatchEvent(new Event("visibilitychange"));
      if(stopText.selection()!==null)throw Error("Hidden selection");
      delete document.hidden;
      const count=editLog.length;
      field.dispatchEvent(new CompositionEvent("compositionend",{data:"late"}));
      if(editLog.length!==count || stopText.selection().composing)throw Error("Late commit");
      stopText(); stopText();
      if(stopText.selection()!==null)throw Error("Detached");
    }""")
    count = page.evaluate("editLog.length")
    page.keyboard.type("x")
    assert page.evaluate("editLog.length") == count
    # Delay grants deterministically. The earlier L/U sequence uses Chromium pointer lock.
    page.evaluate("""async () => {
        const {attach,Kind} = await import("./host.js");
        const el = document.querySelector("canvas");
        el.focus();
        let owner = null, grant, exits = 0;
        const reports = [];
        Object.defineProperty(document,"pointerLockElement",{configurable:true,get:()=>owner});
        el.requestPointerLock = () => new Promise(resolve => grant = () => {
            owner = el;
            document.dispatchEvent(new Event("pointerlockchange"));
            resolve();
        });
        document.exitPointerLock = () => {
            owner = null;
            exits++;
            document.dispatchEvent(new Event("pointerlockchange"));
        };
        const host = attach(el,e=>{if(e.kind===Kind.Capture) reports.push(e.a)});
        try {
            if (await host.capture(new Event("click"))) throw Error("Synthetic capture");
            host.hideCursor(true);
            const pending = host.capture();
            if (host.pointerState()!==5 || await host.capture()) throw Error("Duplicate");
            host.release();
            grant();
            if (await pending || owner || exits!==1 || reports.length) throw Error("Late grant");
            const blurred = host.capture();
            el.blur();
            el.focus();
            grant();
            if (await blurred || owner || exits!==2 || reports.length) throw Error("Late refocus");
            const fresh = host.capture();
            grant();
            if (!await fresh || host.pointerState()!==3) throw Error("Grant");
            host.release();
            if (host.pointerState()!==1 || reports.join()!=="1,0") throw Error("Release");
            const closing = host.capture();
            host();
            grant();
            if (await closing || owner || exits!==4 || host.pointerState()!==-1 ||
                reports.join()!=="1,0") throw Error("Late detach");
        } finally {
            host();
            delete document.pointerLockElement;
            delete document.exitPointerLock;
            delete el.requestPointerLock;
        }
    }""")
    # Re-run on the same canvas. No stale document listeners or pointer capture.
    page.evaluate("""async () => {
        const {attach, capabilities, Kind} = await import("./host.js");
        const el = document.querySelector("canvas");
        el.focus();
        const observer = window.ResizeObserver;
        window.ResizeObserver = undefined;
        try {
            for (let i = 0; i < 3; ++i) {
                const log = [];
                const host = attach(el, e => log.push(e));
                await Promise.resolve();
                if (capabilities(el).observeResize || host.suspended()) throw Error("Detection");
                window.dispatchEvent(new PageTransitionEvent("pagehide", {persisted:true}));
                document.dispatchEvent(new Event("freeze"));
                if (!host.suspended() || host.metrics()[7] || await host.capture())
                    throw Error("Suspension");
                el.dispatchEvent(new KeyboardEvent("keydown", {code:"Space"}));
                window.dispatchEvent(new PageTransitionEvent("pageshow", {persisted:true}));
                if (!host.suspended()) throw Error("Nested suspension");
                el.style.width = (220+i) + "px";
                document.dispatchEvent(new Event("resume"));
                if (host.suspended() || el.width !== 220+i) throw Error("Resume");
                el.style.width = "240px";
                window.dispatchEvent(new Event("resize"));
                if (el.width !== 240) throw Error("Fallback resize");
                const expected = [Kind.Focus,Kind.Resize,Kind.Blur,Kind.Focus,Kind.Resize,Kind.Resize];
                if (log.map(e=>e.kind).join() !== expected.join() ||
                    log.some((e,j) => e.sequence !== j || (j && e.t_ns < log[j-1].t_ns)))
                    throw Error("Lifecycle order " + log.map(e=>e.kind));
                host();
                window.dispatchEvent(new Event("resize"));
                if (!host.suspended() || log.length !== expected.length) throw Error("Late event");
            }
        } finally { window.ResizeObserver = observer; }
        window.pointerHost = attach(el, () => {});
        el.addEventListener("pointerdown", e => window.tracked = e.pointerId, {once:true});
    }""")
    page.locator("canvas").scroll_into_view_if_needed()
    box = page.locator("canvas").bounding_box()
    page.mouse.move(box["x"] + 15, box["y"] + 12)
    page.mouse.down()
    assert page.evaluate("document.querySelector('canvas').hasPointerCapture(tracked)")
    page.evaluate("pointerHost()")
    assert not page.evaluate("document.querySelector('canvas').hasPointerCapture(tracked)")
    page.mouse.up()
    other = browser.new_page(device_scale_factor=2)
    other.goto(page.url.rsplit("/", 1)[0] + "/host.js")
    other.evaluate("""async () => {
        const {attach} = await import('./host.js');
        const create = () => {
            const el = document.createElement("canvas");
            el.tabIndex = 0;
            document.body.append(el);
            const events = [];
            const host = attach(el, e => events.push(e), {width:160,height:90,high_dpi:true});
            return {el, events, host};
        };
        const a = create(), b = create();
        await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
        if (a.host.metrics()[7] !== 320 || b.host.metrics()[8] !== 180) throw Error("Backing scale");
        a.el.focus();
        a.host();
        if (a.el.width !== 300 || a.el.style.width !== "") throw Error("Canvas restore");
        const count = a.events.length;
        b.el.focus();
        if (a.events.length !== count || !b.host.metrics()[9]) throw Error("Event routing");
        b.host();
    }""")
    other.close()
    assert not errors, errors
    if os.getenv("BS_TEST_CLIPBOARD") == "1":
        # Disposable headless context on loopback only. Never inspect pre-existing text.
        origin = "http://127.0.0.1:" + os.getenv("PORT", "8080")
        context = browser.new_context()
        context.grant_permissions(["clipboard-read","clipboard-write"],origin=origin)
        demo = context.new_page()
        demo.on("pageerror",lambda error:errors.append(str(error)))
        demo.goto(origin)
        demo.wait_for_function("document.querySelector('#copySample').onclick !== null")
        def status(text):
            demo.wait_for_function("s=>document.querySelector('#clipStatus').textContent===s",arg=text)
        demo.click("#copySample")
        status("Sample copied")
        demo.click("#inspectPaste")
        status("Sample matched")
        demo.evaluate("document.querySelector('#inspectPaste').click()")
        status("Clipboard permission denied")
        demo.evaluate("""() => {
            window.calls=0;
            Object.defineProperty(navigator,"clipboard",{configurable:true,value:{
                readText(){ calls++; return Promise.resolve("é".repeat(513)) }
            }});
        }""")
        demo.click("#inspectPaste")
        status("Paste too large")
        demo.evaluate("()=>{navigator.clipboard.readText=()=>Promise.reject(new DOMException('Denied','NotAllowedError'))}")
        demo.click("#inspectPaste")
        status("Clipboard permission denied")
        demo.evaluate("""async()=>{
            const {attachClipboard}=await import("./host.js");
            const adapter=attachClipboard();
            window.results=[];
            navigator.clipboard.readText=()=>new Promise(resolve=>window.complete=resolve);
            document.querySelector("#inspectPaste").onclick=async e=>{
                const pending=adapter.read(e,32);
                results.push((await adapter.read(e,32)).status);
                adapter.close();
                complete("discard");
                results.push((await pending).status);
            };
        }""")
        demo.click("#inspectPaste")
        demo.wait_for_function("results.join(',')==='-7,-5'")
        assert not errors,errors
        context.close()
        print("Clipboard sample, activation, denial, size, busy and close passed")
    burst = browser.new_page()
    burst.on("pageerror", lambda error: errors.append(str(error)))
    burst.goto(page.url.split("?")[0] + "?capacity=8&batch=1")
    burst.get_by_text("Presses 0 · Releases 0", exact=True).wait_for(timeout=5000)
    burst.locator("canvas").evaluate("""el=>{
        for(let i=0;i<2;i++){
            el.focus();
            el.dispatchEvent(new KeyboardEvent("keydown",{code:"Space"}));
            for(let j=0;j<96;j++)
                el.dispatchEvent(new PointerEvent("pointermove",{pointerType:"mouse",clientX:j}));
            el.blur();
        }
    }""")
    burst.get_by_text("Presses 2 · Releases 2", exact=True).wait_for(timeout=5000)
    stats = burst.locator("#status").inner_text()
    assert "Paused" in stats and "Peak 8/8" in stats and "Queued 0" in stats,stats
    assert "Early drains 0" not in stats and not errors,(stats,errors)
    print("Bounded burst and focus recovery passed")
    field=burst.locator("#editor")
    field.focus()
    burst.keyboard.insert_text("A🐾日B")
    field.evaluate("e=>e.setSelectionRange(1,4,'backward')")
    burst.get_by_text("UTF-8 bytes · Anchor 8 · Caret 1",exact=True).wait_for(timeout=4000)
    field.evaluate("e=>e.setSelectionRange(2,2)")
    burst.get_by_text("Selection splits a character",exact=True).wait_for(timeout=4000)
    field.evaluate("e=>e.setSelectionRange(1,4)")
    ime=burst.context.new_cdp_session(burst)
    ime.send("Input.imeSetComposition", {"text":"猫","selectionStart":1,"selectionEnd":1})
    burst.get_by_text("Composing",exact=True).wait_for(timeout=4000)
    ime.send("Input.insertText", {"text":"猫"})
    assert field.input_value()=="A猫B"
    burst.get_by_text("UTF-8 bytes · Anchor 4 · Caret 4",exact=True).wait_for(timeout=4000)
    field.blur()
    assert field.input_value()==""
    burst.evaluate("""async()=>{
        const {attachText}=await import("./host.js");
        const el=document.querySelector("#editor");
        const log=[];
        const stop=attachText(el,e=>log.push(e));
        el.focus();
        el.type="password";
        el.dispatchEvent(new InputEvent("input",{data:"secret",inputType:"insertText"}));
        if(stop.selection() || log.length)throw Error("Changed type");
        stop();
        el.type="text";
    }""")
    assert not errors,errors
    print("UTF-16 selection, UTF-8 offsets, simulated IME replacement and blur passed")
    browser.close()
