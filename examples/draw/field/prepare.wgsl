@group(0) @binding(0) var<uniform> settings:array<vec4u,2>;
@group(0) @binding(1) var<storage,read_write> work:array<u32>;
@group(0) @binding(2) var<storage,read_write> draws:array<u32>;
@compute @workgroup_size(1) fn cs() {
    work[0]=(min(settings[1].x,2560u)+63u)/64u;
    work[1]=1;
    work[2]=1;
    for(var i=0u;i<9u;i++) { draws[i]=0; }
    draws[0]=6;
    draws[4]=6;
}
