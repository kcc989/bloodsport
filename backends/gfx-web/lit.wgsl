// LitView and LitVertex in packages/gfx/lit.blood
struct View {
    right: vec4f, up: vec4f, forward: vec4f, eye: vec4f,
    sun: vec4f, focus: vec4f, draw: vec4u,
}
struct Vertex { position: vec3f, rgb: u32 }
@group(0) @binding(0) var<uniform> view: View;
@group(0) @binding(1) var<storage,read> vertices: array<Vertex>;
@group(0) @binding(2) var shadow: texture_depth_2d;

@group(0) @binding(6) var atlas: texture_2d<f32>;

fn light_clip(p: vec3f) -> vec4f {
    let sun = normalize(view.sun.xyz);
    let right = normalize(cross(vec3f(0,1,0), sun));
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
    @location(3) @interpolate(flat) textured: u32,
}
@vertex fn surface(@builtin(vertex_index) i: u32, @builtin(instance_index) k: u32) -> Surface {
    let vertex = vertices[k * view.draw.x + i];
    let v = vertex.position - view.eye.xyz;
    let z = dot(view.forward.xyz, v);
    let near = view.forward.w;
    let far = view.eye.w;
    let clip = vec4f(dot(view.right.xyz, v) * view.right.w,
                     dot(view.up.xyz, v) * view.up.w,
                     (z-near) * far / (far-near), z);
    return Surface(clip, vertex.position, unpack4x8unorm(vertex.rgb).bgr,
                   vec2f(vec2u(vertex.rgb, vertex.rgb >> 15u) & vec2u(32767u)) / 32767.0,
                   vertex.rgb >> 31u);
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
@fragment fn shade(in: Surface) -> @location(0) vec4f {
    let n = normalize(cross(dpdy(in.world), dpdx(in.world)));
    let diffuse = max(dot(n,normalize(view.sun.xyz)), 0.0);
    let lit = 0.46 + 0.7 * diffuse * visibility(in.world + 0.012*n);
    let fog = smoothstep(2.0, 6.3, length(in.world.xz));
    var color = in.albedo;
    if (in.textured != 0u) {
        let size = textureDimensions(atlas);
        color = textureLoad(atlas, vec2i(min(vec2u(in.uv * vec2f(size)), size-1u)), 0).rgb;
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
    let row = rows[i % view.draw.x];
    let base = (i / view.draw.x) * view.draw.w;
    let p = vec4f(row.position, 1);
    var result = vec3f(0);
    var total = 0.0;
    for (var j = 0u; j < 4u; j++) {
        let w = row.weights[j];
        if (w > 0.0) {
            let m = palette[base + row.joints[j]];
            result += vec3f(dot(m.x,p), dot(m.y,p), dot(m.z,p)) * w;
            total += w;
        }
    }
    skinned[i] = Vertex(result / total, row.rgb);
}
