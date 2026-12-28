// Bloodshot ParticleInst and particle_ink coverage, MIT 9cd73ba.
// Premultiplied source-over into a linear color attachment in instance order.
struct Particle {
    position_size:vec4f, velocity_rotation:vec4f, rgba:vec4f,
    index:vec2u, age:f32, life:f32,
}
struct Style {
    near:f32, far:f32, distance:f32, flags:u32,
    feather:f32, fade_in:f32, fade_out:f32, pad:u32,
}
@group(0) @binding(0) var plane:texture_depth_2d;
@group(0) @binding(1) var<storage,read> particles:array<Particle>;
@group(0) @binding(2) var<uniform> style:Style;
struct Sprite {
    @builtin(position) position:vec4f,
    @location(0) local:vec2f,
    @location(1) @interpolate(flat) size_depth:vec2f,
    @location(2) @interpolate(flat) color:vec4f,
}
@vertex fn vs(@builtin(vertex_index) vertex:u32,@builtin(instance_index) i:u32) -> Sprite {
    var v:Sprite;
    v.position=vec4f(2,2,0,1);
    if i>=arrayLength(&particles) { return v; }
    let p=particles[i];
    let z=p.position_size.z;
    let r=min(1e7,p.position_size.w*.5);
    if p.age>=p.life || r<=0 || z<style.near || z>style.far || p.rgba.a<=0 { return v; }
    let j=array<u32,6>(0,1,2,2,1,3)[vertex];
    let uv=vec2f(f32(j&1u),f32(j>>1u))*2-1;
    v.local=uv*(r+.5);
    let xy=p.position_size.xy+v.local;
    v.position=vec4f(xy/vec2f(textureDimensions(plane))*vec2f(2,-2)+vec2f(-1,1),0,1);
    v.size_depth=vec2f(r,z);
    var fade=1.;
    if style.fade_in>0 { fade*=saturate(p.age/style.fade_in); }
    if style.fade_out>0 { fade*=saturate((p.life-p.age)/style.fade_out); }
    v.color=p.rgba*fade;
    return v;
}
@fragment fn fs(v:Sprite) -> @location(0) vec4f {
    let depth=textureLoad(plane,vec2i(v.position.xy),0);
    // Swap endpoints directly. Subtracting tiny reversed depths from one
    // loses distant separation before perspective reconstruction.
    let reversed=(style.flags&2u)!=0;
    let start=select(style.near,style.far,reversed);
    let end=select(style.far,style.near,reversed);
    var surface=mix(start,end,depth);
    if (style.flags&1u)!=0 {
        surface=style.near*style.far/mix(end,start,depth);
    }
    let gap=surface-v.size_depth.y;
    if gap<=0 { return vec4f(0); }
    let r=v.size_depth.x;
    let radial=length(v.local);
    var coverage=saturate(r+.5-radial)*saturate(2*r);
    if style.feather>0 { coverage*=1-smoothstep(1-max(style.feather,1e-6),1.,radial/r); }
    if style.distance>0 { coverage*=saturate(gap/style.distance); }
    return v.color*coverage;
}
