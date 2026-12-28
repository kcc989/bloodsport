// LitView and LitVertex in packages/gfx/lit.blood
struct Strip { a: vec4f, b: vec4f, color: vec4f }
struct View {
    right: vec4f, up: vec4f, forward: vec4f, eye: vec4f,
    sun: vec4f, focus: vec4f, draw: vec4u,
    directional: vec4f, point: vec4f, radiance: vec3f, count: u32,
    strips: array<Strip,64>,
}
struct Vertex { position: vec3f, rgb: u32 }
@group(0) @binding(0) var<uniform> view: View;
@group(0) @binding(1) var<storage,read> vertices: array<Vertex>;
@group(0) @binding(2) var shadow: texture_depth_2d;

@group(0) @binding(6) var atlas: texture_2d<f32>;

@group(0) @binding(7) var filtering: sampler;

fn light_clip(p: vec3f) -> vec4f {
    let sun = normalize(view.sun.xyz);
    let axis = select(vec3f(0,1,0),vec3f(0,0,1),abs(sun.y)>0.999);
    let right = normalize(cross(axis, sun));
    let up = cross(sun, right);
    let rel = (p - view.focus.xyz) / view.sun.w;
    return vec4f(dot(rel, right), dot(rel, up), 0.5 - dot(rel, sun)*0.5, 1);
}
@vertex fn caster(@builtin(vertex_index) i: u32, @builtin(instance_index) k: u32)
        -> @builtin(position) vec4f {
    return light_clip(vertices[k * view.draw.x + i].position);
}
struct Surface {
    @builtin(position) clip: vec4f,
    @location(0) world: vec3f,
    @location(1) albedo: vec3f,
    @location(2) uv: vec2f,
    @location(4) normal: vec3f,
    @location(3) @interpolate(flat) textured: u32,
}
fn project(p: vec3f) -> vec4f {
    let v = p - view.eye.xyz;
    let z = dot(view.forward.xyz, v);
    let near = view.forward.w;
    let far = view.eye.w;
    return vec4f(dot(view.right.xyz, v) * view.right.w,
                     dot(view.up.xyz, v) * view.up.w,
                     (z-near) * far / (far-near), z);
}
@vertex fn surface(@builtin(vertex_index) i: u32, @builtin(instance_index) k: u32) -> Surface {
    let vertex = vertices[k * view.draw.x + i];
    var normal = vec3f(0);
    if (view.focus.w == 1.0 && k*view.draw.x+i < view.draw.x*view.draw.y) {
        normal = vertices[arrayLength(&vertices)-1u-(k*view.draw.x+i)].position;
    }
    let clip = project(vertex.position);
    return Surface(clip, vertex.position, unpack4x8unorm(vertex.rgb).bgr,
                   vec2f(vec2u(vertex.rgb, vertex.rgb >> 15u) & vec2u(32767u)) / 32767.0,
                   normal, vertex.rgb >> 31u);
}
fn visibility(p: vec3f) -> f32 {
    let q = light_clip(p);
    if (view.draw.y == 0u || view.draw.z == 0u || any(abs(q.xy) >= vec2f(1.0 - 4.0 / f32(textureDimensions(shadow).x))) || q.z < 0.0 || q.z > 1.0) {
        return 1.0;
    }
    let uv = q.xy * vec2f(0.5, -0.5) + 0.5;
    let pixel = vec2i(uv * vec2f(textureDimensions(shadow)));
    var sum = 0.0;
    for (var y = -1; y <= 1; y++) {
        for (var x = -1; x <= 1; x++) {
            let closest = textureLoad(shadow, pixel + vec2i(x,y), 0);
            sum += select(0.0, 1.0, q.z - 0.0025 <= closest);
        }
    }
    return sum / 9.0;
}
override coverage: bool = false;
@fragment fn shade(in: Surface) -> @location(0) vec4f {
    if (coverage) { return vec4f(1.0/255.0); }
    var n = normalize(cross(dpdy(in.world), dpdx(in.world)));
    if (dot(in.normal,in.normal) > 0.0001) { n = normalize(in.normal); }
    let diffuse = max(dot(n,normalize(view.sun.xyz)), 0.0);
    let direct = diffuse * visibility(in.world + 0.012*n);
    var lit = vec3f(0.46 + 0.7 * direct);
    if (view.focus.w == 1.0) {
        let delta = view.point.xyz - in.world;
        let distance = max(length(delta),0.0001);
        let falloff = max(1.0-distance/max(view.point.w,0.0001),0.0);
        let local = max(dot(n,delta/distance),0.0)*falloff*falloff;
        lit = view.directional.rgb*direct + vec3f(view.directional.a) + view.radiance*local;
    }
    let fog = smoothstep(2.0, 6.3, length(in.world.xz));
    var color = in.albedo;
    if (in.textured != 0u) {
        color = textureSampleLevel(atlas, filtering, in.uv, 0.0).rgb;
    }
    return vec4f(mix(color * lit, vec3f(0.05, 0.085, 0.15), fog), 1);
}

// Immutable 48-byte bind rows and compacted affine palettes. One compute
// invocation per vertex, shared by camera and light indexed draws.
struct Bind {
    position: vec3f,
    joints: array<u32,4>,
    weights: array<f32,4>,
    rgb: u32,
}
struct Joint { x: vec4f, y: vec4f, z: vec4f }
@group(0) @binding(3) var<storage,read> rows: array<Bind>;
@group(0) @binding(4) var<storage,read> palette: array<Joint>;
@group(0) @binding(5) var<storage,read_write> skinned: array<Vertex>;

@compute @workgroup_size(64)
fn skin(@builtin(global_invocation_id) id: vec3u) {
    let i = id.x;
    if (i >= view.draw.x * view.draw.y) { return; }
    deform(i,vec3f(0));
}

// Target-major tightly packed XYZ offsets, instance-major signed weights.
// Only this entry point requires the two additional storage bindings.
@group(0) @binding(8) var<storage,read> offsets: array<f32>;
@group(0) @binding(9) var<storage,read> coefficients: array<f32>;
@compute @workgroup_size(64)
fn morph_skin(@builtin(global_invocation_id) id: vec3u) {
    let i = id.x;
    let stride = view.draw.x;
    if (i >= stride * view.draw.y) { return; }
    let targets = arrayLength(&offsets)/(3u*stride);
    var delta = vec3f(0);
    for (var t=0u; t<targets; t++) {
        let w = coefficients[(i/stride)*targets+t];
        let j = 3u*(t*stride+i%stride);
        delta += w*vec3f(offsets[j],offsets[j+1u],offsets[j+2u]);
    }
    deform(i,delta);
}

fn deform(i:u32,delta:vec3f) {
    let row = rows[i % view.draw.x];
    let base = (i / view.draw.x) * view.draw.w;
    let p = vec4f(row.position + delta, 1);
    var result = vec3f(0);
    let bindNormal = vec3f(vec3u(row.joints[0],row.joints[1],row.joints[2]) >> vec3u(16u))/32767.5-1.0;
    var normal = vec3f(0);
    var total = 0.0;
    for (var j = 0u; j < 4u; j++) {
        let w = row.weights[j];
        if (w > 0.0) {
            let m = palette[base + (row.joints[j] & 65535u)];
            result += vec3f(dot(m.x,p), dot(m.y,p), dot(m.z,p)) * w;
            if (view.focus.w == 1.0) {
                normal += vec3f(dot(m.x.xyz,bindNormal),dot(m.y.xyz,bindNormal),dot(m.z.xyz,bindNormal))*w;
            }
            total += w;
        }
    }
    if (view.focus.w == 1.0) {
        skinned[arrayLength(&skinned)-1u-i] = Vertex(normal,0u);
    }
    skinned[i] = Vertex(result / total, row.rgb);
}

struct Sprite {
    @builtin(position) clip: vec4f,
    @location(0) coord: vec2f,
    @location(1) color: vec4f,
}
@vertex fn streak(@builtin(vertex_index) i: u32, @builtin(instance_index) k: u32) -> Sprite {
    let s = view.strips[k];
    let corner = array<vec2f,6>(vec2f(-1,-1),vec2f(1,-1),vec2f(1,1),
                                vec2f(-1,-1),vec2f(1,1),vec2f(-1,1))[i];
    let d = s.b.xyz-s.a.xyz;
    let edge = select(s.a,s.b,corner.x>0.0);
    let side = cross(d,view.forward.xyz);
    if (dot(side,side)<1e-10) {
        let shift = view.right.xyz*corner.x + view.up.xyz*corner.y;
        return Sprite(project(edge.xyz+shift*edge.w),corner,s.color);
    }
    return Sprite(project(edge.xyz+normalize(side)*corner.y*edge.w),vec2f(0,corner.y),s.color);
}
@fragment fn glow(in: Sprite) -> @location(0) vec4f {
    let alpha = in.color.a*(1.0-smoothstep(0.12,1.0,length(in.coord)));
    return vec4f(in.color.rgb*alpha,alpha);
}
