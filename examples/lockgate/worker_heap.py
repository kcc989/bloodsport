"""CDP diagnostics for the private Lockgate job worker. Keep snapshots in memory only."""
from collections import Counter
import json
from time import perf_counter

def workers(cdp):
    return [t["targetId"] for t in cdp.send("Target.getTargets")["targetInfos"]
            if t["type"]=="worker" and t["url"].endswith("/job.mjs")]

def retired(page,cdp):
    deadline=perf_counter()+5
    while workers(cdp):
        if perf_counter()>deadline:
            raise TimeoutError("Job worker still attached")
        page.wait_for_timeout(10)

def histogram(chunks):
    data=json.loads("".join(chunks))
    meta=data["snapshot"]["meta"]
    fields=meta["node_fields"]
    kind,name,size=[fields.index(k) for k in ("type","name","self_size")]
    types=meta["node_types"][kind]
    strings,nodes=data["strings"],data["nodes"]
    counts,sizes=Counter(),Counter()
    for i in range(0,len(nodes),len(fields)):
        key=types[nodes[i+kind]]
        if key=="object" and not strings[nodes[i+name]].startswith("system / Context"):
            key+="/"+strings[nodes[i+name]]
        counts[key]+=1
        sizes[key]+=nodes[i+size]
    return counts,sizes

def heap(page,cdp,snapshots=False):
    targets=workers(cdp)
    assert len(targets)==1,targets
    sid=cdp.send("Target.attachToTarget",{"targetId":targets[0]})["sessionId"]
    replies={}
    chunks=[]
    def receive(event):
        if event["sessionId"]==sid:
            msg=json.loads(event["message"])
            if "id" in msg:
                replies[msg["id"]]=msg
            elif msg["method"]=="HeapProfiler.addHeapSnapshotChunk":
                chunks.append(msg["params"]["chunk"])
    cdp.on("Target.receivedMessageFromTarget",receive)
    def command(method):
        ident=len(replies)+1
        payload=json.dumps(dict(id=ident,method=method))
        cdp.send("Target.sendMessageToTarget",{"sessionId":sid,"message":payload})
        deadline=perf_counter()+30
        while ident not in replies:
            if perf_counter()>deadline:
                raise TimeoutError(method)
            page.wait_for_timeout(10)
        reply=replies[ident]
        assert "result" in reply,reply
        return reply["result"]
    try:
        before=command("Runtime.getHeapUsage")
        command("HeapProfiler.collectGarbage")
        after=command("Runtime.getHeapUsage")
        if snapshots:
            command("HeapProfiler.enable")
            command("HeapProfiler.takeHeapSnapshot")
        return [before,after],histogram(chunks) if snapshots else None
    finally:
        cdp.remove_listener("Target.receivedMessageFromTarget",receive)
        cdp.send("Target.detachFromTarget",{"sessionId":sid})

def changes(baseline,current):
    counts,sizes=current
    old_counts,old_sizes=baseline
    keys=counts.keys()|old_counts.keys()
    return sorted(((sizes[k]-old_sizes[k],counts[k]-old_counts[k],k) for k in sorted(keys) if sizes[k]!=old_sizes[k]),
                  key=lambda item:abs(item[0]),reverse=True)[:15]

def profile(page,cdp,limit):
    kinds=("rcConfig","RecastCalcGridSizeResult","dtNavMeshParams","dtMeshHeader","dtMeshTile",
           "dtLink","dtPoly","dtOffMeshConnection","rcHeightfield","rcCompactHeightfield","rcPolyMesh","rcPolyMeshDetail",
           "rcContourSet","rcChunkyTriMeshNode")
    page.evaluate("async ()=>{window.jobs=(await import('./jobs.mjs')).createJobs()}")
    expected=None
    targets=set()
    for generation in range(2):
        for index in range(1,limit+1):
            r=page.evaluate("""async ()=>{
              const request=await jobs.prepare({count:50,topology:true});
              const r=await request.start();
              if(!r.summary)throw Error(r.error);
              return {...r,summary:[...r.summary]};
            }""")
            assert r["id"]==generation*limit+index and r["cold"]==(index==1)
            stable=[v for i,v in enumerate(r["summary"]) if i not in (20,24)]
            if expected is None:
                expected=stable
            assert stable==expected
            if index not in (2,12,24,48,limit):
                continue
            usage,data=heap(page,cdp,True)
            if index==2:
                baseline=data
                target,=workers(cdp)
                assert target not in targets
                targets.add(target)
            assert workers(cdp)==[target]
            counts={k:data[0]["object/"+k] for k in kinds}
            print(json.dumps(dict(generation=generation,jobs=index,usage=usage,linear=r["bytes"],
                                  wrappers=counts,changes=changes(baseline,data))),flush=True)
            # Address-zero sentinels may persist for borrowed types.
            assert all(counts[k]==0 for k in kinds[:3]) and max(counts.values())<=1,counts
        if generation==0:
            assert page.evaluate("jobs.recycle()")
        else:
            page.evaluate("jobs.close()")
        retired(page,cdp)
    stats=page.evaluate("jobs.stats()")
    assert stats["launches"]==stats["retired"]==2 and not stats["pending"]
    print(stats)

if __name__=="__main__":
    from argparse import ArgumentParser
    from functools import partial
    from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
    from pathlib import Path
    from threading import Thread
    import shutil
    from playwright.sync_api import sync_playwright

    parser=ArgumentParser()
    parser.add_argument("--limit",type=int,default=24,help="jobs before rotation")
    limit=parser.parse_args().limit
    if limit<2:
        parser.error("at least two jobs per worker")
    folder=Path(__file__).resolve().parents[2]/"target/lockgate"
    handler=partial(SimpleHTTPRequestHandler,directory=folder)
    with ThreadingHTTPServer(("127.0.0.1",0),handler) as server, sync_playwright() as runner:
        Thread(target=server.serve_forever,daemon=True).start()
        browser=runner.chromium.launch(executable_path=shutil.which("chromium"))
        page=browser.new_page()
        page.goto(f"http://127.0.0.1:{server.server_port}/live.html")
        try:
            profile(page,browser.new_browser_cdp_session(),limit)
        finally:
            browser.close()
            server.shutdown()
