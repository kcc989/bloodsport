fn radiance(p:vec2f) -> vec4f {
    let q=local(p);
    if !carriage(q) { return vec4f(city(p),8); }
    var c=vec3f(.015,.59,.54);
    if q.y>9 { c=vec3f(.006,.034,.09); }
    if q.y< -11 || (q.y>4 && q.y<7) { c=vec3f(.94,.87,.62); }
    if abs(q.y+4)<6 && abs(q.x)<43 && fract((q.x+42)/14)<.82 {
        c=vec3f(1,.64,.22);
    }
    if abs(q.y-7)<2 && q.x>41 { c=vec3f(1); }
    return vec4f(c,2);
}
@fragment fn fs(@builtin(position) pos:vec4f) -> @location(0) vec4f {
    let count=clamp(u32(scene.sample_key.z),1u,4u);
    var sum=vec4f(0);
    for(var j=0u;j<count;j++) {
        for(var i=0u;i<count;i++) {
            let p=floor(pos.xy)+(vec2f(f32(i),f32(j))+.5)/f32(count)+scene.sample_key.xy;
            sum+=radiance(world(p));
        }
    }
    return sum/f32(count*count);
}
