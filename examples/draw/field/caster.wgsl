@group(0) @binding(0) var<uniform> batch:vec4u;
@vertex fn vs(@location(0) xy:vec2f,@builtin(instance_index) index:u32) -> @builtin(position) vec4f {
    let id=index+batch.x;
    let center=vec2f(16)+24*vec2f(f32(id%5),f32(id/5));
    let ndc=(xy+center)/vec2f(64,-40)+vec2f(-1,1);
    return vec4f(ndc,0.25,1);
}
