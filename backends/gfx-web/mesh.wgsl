struct Camera {
    right: vec4f,
    up: vec4f,
    forward: vec4f,
    eye: vec4f,
}
@group(0) @binding(0) var<uniform> camera: Camera;
@group(0) @binding(1) var<uniform> tint: vec4f;
@group(0) @binding(2) var albedo: texture_2d<f32>;
@group(0) @binding(3) var nearest: sampler;

struct Surface {
    @builtin(position) clip: vec4f,
    @location(0) normal: vec3f,
    @location(1) uv: vec2f,
}
@vertex fn mesh(@location(0) p: vec3f, @location(1) n: vec3f,
                @location(2) uv: vec2f) -> Surface {
    let v = p - camera.eye.xyz;
    let z = dot(camera.forward.xyz, v);
    let near = camera.forward.w;
    let far = camera.eye.w;
    let clip = vec4f(dot(camera.right.xyz, v) * camera.right.w,
                     dot(camera.up.xyz, v) * camera.up.w,
                     (z - near) * far / (far - near), z);
    return Surface(clip, n, uv);
}

@fragment fn shade(in: Surface) -> @location(0) vec4f {
    let diffuse = max(dot(normalize(in.normal), normalize(vec3f(0.35, 0.8, 0.6))), 0.0);
    let texel = textureSample(albedo, nearest, in.uv);
    return vec4f(texel.rgb * tint.rgb * (0.34 + 0.8 * diffuse), 1.0);
}
