async () => {
    async function bytes(file) {
        const response = await fetch(file);
        if (!response.ok) throw Error(file);
        return new Uint8Array(await response.arrayBuffer());
    }
    async function load(file, env = {}) {
        const {instance} = await WebAssembly.instantiate(await bytes(file), {env});
        instance.exports.__wasm_call_ctors?.();
        return instance.exports;
    }
    const app = await load('drop.wasm', await load('solver.wasm'));
    const replay = await bytes("query.bin");
    const n = replay.length / 12;
    if (!Number.isInteger(n) || n !== 3696) throw Error("query packet length");
    const queries = app.blood_alloc(8*n,16), verdicts = app.blood_alloc(4*n,16);
    new Uint8Array(app.memory.buffer,queries,8*n).set(replay.subarray(0,8*n));
    if (app.query_replay(queries,2*n-1,verdicts,n)) throw Error("accepted truncated query packet");
    for (let pass=0;pass<2;pass++) {
        new Uint32Array(app.memory.buffer,verdicts,n).fill(2);
        if (!app.query_replay(queries,2*n,verdicts,n)) throw Error("query recovery or ordering");
        const actual = new Uint32Array(app.memory.buffer,verdicts,n);
        const expected = new Uint32Array(replay.buffer,8*n,n);
        const mismatch = actual.findIndex((v,i)=>v!==expected[i]);
        if (mismatch>=0) throw Error("query verdict "+mismatch);
    }
    const graph = await bytes('mechanism.bpsc');
    const checks = await bytes('mechanism.checks');
    const src = app.blood_alloc(4096,16);
    const graphBytes = () => new Uint8Array(app.memory.buffer,src,graph.length);
    if (!src || app.rig_bytes(.65,src,4096)!==graph.length ||
        graphBytes().some((v,i) => v!==graph[i])) throw Error('different graph encoding');
    if (checks.length!==8*graph.length) throw Error('missing graph checks');
    for (let n=0;n<graph.length;n++)
        if (app.rig_valid(src,n)) throw Error('accepted graph prefix '+n);
    for (let i=0;i<checks.length;i++) {
        graphBytes()[i>>3] ^= 1<<(i%8);
        if (app.rig_valid(src,graph.length)!==checks[i]) throw Error('graph mutation '+i);
        graphBytes()[i>>3] ^= 1<<(i%8);
    }
    const terrain = await bytes("terrain.bpsc");
    new Uint8Array(app.memory.buffer,src,terrain.length).set(terrain);
    if (!app.rig_valid(src,terrain.length) || !app.terrain_test(src,terrain.length))
        throw Error("terrain did not round trip and simulate");
    app.blood_free(src,4096);
    const data = await bytes('table.bpsc');
    const expected = await bytes('verdicts.bin');
    const addr = app.blood_alloc(data.length, 16);
    if (!addr || app.table_bytes(addr, data.length) !== data.length) throw Error('size');
    const buffer = () => new Uint8Array(app.memory.buffer, addr, data.length);
    if (buffer().some((v,i) => v !== data[i])) throw Error('scene bytes differ');
    for (let n = 0; n < data.length; n++)
        if (app.scene_valid(addr,n)) throw Error('accepted truncation '+n);
    for (let i = 0; i < data.length*8; i++) {
        buffer()[i>>3] ^= 1 << (i%8);
        if (app.scene_valid(addr,data.length) !== expected[i]) throw Error('mutation '+i);
        buffer()[i>>3] ^= 1 << (i%8);
    }
    if (!app.scene_valid(addr,data.length)) throw Error('valid scene rejected');
    app.blood_free(addr,data.length);
    const out = app.blood_alloc(3840,16);
    if (!out) throw Error('pose buffer');
    for (const tilt of [NaN,Infinity,-Infinity,1,-1])
        if (app.table_run(tilt,out,960)) throw Error('invalid tilt');
    if (app.table_run(0,out,959)) throw Error('undersized output');
    for (let i=0;i<32;i++) {
        if (app.table_run(i%2 ? .08 : -.08,out,960)!==120) throw Error('lifecycle');
        const x = new Float32Array(app.memory.buffer,out,960)[954];
        if (!(i%2 ? x<-.5 : x>.5)) throw Error('direction');
    }
    app.blood_free(out,3840);
    // Independent WASM workers cannot exchange a world handle. Exercise
    // concurrent arenas with opposite inputs and private linear memories.
    const source = `onmessage = async ({data:[root, tilt]}) => {
        const instantiate = async (file, env={}) => {
            const {instance}=await WebAssembly.instantiate(await (await fetch(root+file)).arrayBuffer(), {env});
            instance.exports.__wasm_call_ctors?.();
            return instance.exports;
        };
        const app=await instantiate("drop.wasm",await instantiate("solver.wasm"));
        const ptr=app.blood_alloc(3840,16);
        for (let i=0; i<12; i++) {
            if (!ptr || app.table_run(tilt,ptr,960)!==120) throw Error("worker lifecycle");
        }
        const x=new Float32Array(app.memory.buffer,ptr,960)[954];
        app.blood_free(ptr,3840);
        postMessage(x);
    }`;
    const url = URL.createObjectURL(new Blob([source],{type:"text/javascript"}));
    const workers = [new Worker(url), new Worker(url)];
    try {
        const results = await Promise.all(workers.map((worker,i) => new Promise((resolve,reject) => {
            worker.onmessage = e => resolve(e.data);
            worker.onerror = e => reject(Error(e.message));
            worker.postMessage([new URL(".",location.href).href,i ? -.08 : .08]);
        })));
        if (!(results[0]<-.5 && results[1]>.5)) throw Error("worker isolation");
    } finally {
        workers.forEach(worker => worker.terminate());
        URL.revokeObjectURL(url);
    }
    return expected.length;
}
