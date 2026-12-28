@group(0) @binding(0) var tex:texture_2d<f32>;
@group(0) @binding(1) var tap:sampler;
@group(0) @binding(2) var<uniform> vertices:array<vec4f,6>;
struct Output { @builtin(position) position:vec4f, @location(0) uv:vec2f }
@vertex fn vs(@builtin(vertex_index) i:u32) -> Output {
  let v=vertices[i];
  return Output(vec4f(2*v.xy,0,1),v.zw);
}
@fragment fn fs(in:Output) -> @location(0) vec4f {
  return textureSampleLevel(tex,tap,in.uv,0);
}
