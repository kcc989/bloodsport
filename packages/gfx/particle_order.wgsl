// Single workgroup, 64 contiguous input runs. Exclusive lane offsets retain
// source order in compaction and in each least-significant-digit radix pass.
struct Config {
    extent:vec2f, count:u32, budget:u32, sort_depth:u32,
}
struct Particle {
    position_size:vec4f, velocity_rotation:vec4f, rgba:vec4f,
    index:vec2u, age:f32, life:f32,
}
@group(0) @binding(0) var<uniform> config:Config;
@group(0) @binding(1) var<storage,read> source:array<Particle>;
@group(0) @binding(2) var<storage,read_write> output:array<Particle>;
@group(0) @binding(3) var<storage,read_write> args:array<u32>;
var<workgroup> bins:array<u32,1024>;
var<workgroup> totals:array<u32,16>;
fn visible(i:u32) -> bool {
    let p=source[i];
    let r=p.position_size.w*.5;
    let xy=p.position_size.xy;
    return p.age<p.life && p.rgba.a>0 && p.position_size.z>0 && r>0 &&
        all(xy+r+.5>vec2f(0)) && all(xy-r-.5<config.extent);
}
fn digit(i:u32,shift:u32) -> u32 {
    return (~bitcast<u32>(source[i].position_size.z)>>shift)&15u;
}
@compute @workgroup_size(64) fn cs(@builtin(local_invocation_index) lane:u32) {
    let n=min(config.count,8192u);
    // Invalid ranges fail closed. Word 5 signals inadequate bound storage.
    let valid=config.count<=8192 && n<=arrayLength(&source) &&
        config.budget<=arrayLength(&output) && arrayLength(&args)>=8+2*n;
    let run=select(0u,(n+63)/64,valid);
    let begin=run*lane;
    let end=min(n,begin+run);
    var count=0u;
    for(var j=begin;j<end;j++) { count+=u32(visible(j)); }
    bins[lane]=count;
    workgroupBarrier();
    if lane==0 {
        var prefix=0u;
        for(var i=0u;i<64;i++) {
            let size=bins[i];
            bins[i]=prefix;
            prefix+=size;
        }
        totals[0]=min(prefix,config.budget);
        if arrayLength(&args)>=4 {
            args[0]=6; args[1]=totals[0]; args[2]=0; args[3]=0;
        }
        if arrayLength(&args)>=8 {
            args[4]=prefix; args[5]=u32(!valid); args[6]=0; args[7]=0;
        }
    }
    workgroupBarrier();
    let kept=totals[0];
    var dst=bins[lane];
    for(var j=begin;j<end && dst<kept;j++) {
        if visible(j) { args[8+dst]=j; dst++; }
    }
    storageBarrier();
    workgroupBarrier();
    let chunk=(kept+63)/64;
    let lo=chunk*lane;
    let hi=min(kept,lo+chunk);
    var src=8u;
    var tmp=8+n;
    if config.sort_depth!=0 {
        for(var shift=0u;shift<32;shift+=4) {
            for(var k=0u;k<16;k++) { bins[k*64+lane]=0; }
            for(var j=lo;j<hi;j++) { bins[digit(args[src+j],shift)*64+lane]++; }
            workgroupBarrier();
            if lane<16 {
                var sum=0u;
                for(var j=lane*64;j<(lane+1)*64;j++) {
                    let size=bins[j];
                    bins[j]=sum;
                    sum+=size;
                }
                totals[lane]=sum;
            }
            workgroupBarrier();
            var base=0u;
            for(var k=0u;k<16;k++) {
                bins[k*64+lane]+=base;
                base+=totals[k];
            }
            for(var j=lo;j<hi;j++) {
                let i=args[src+j];
                let b=digit(i,shift)*64+lane;
                args[tmp+bins[b]]=i;
                bins[b]++;
            }
            storageBarrier();
            workgroupBarrier();
            let swap=src;
            src=tmp;
            tmp=swap;
        }
    }
    for(var j=lo;j<hi;j++) { output[j]=source[args[src+j]]; }
}
