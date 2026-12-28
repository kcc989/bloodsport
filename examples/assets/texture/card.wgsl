@group(0) @binding(0) var<storage,read_write> pixels:array<u32>;
@group(0) @binding(1) var tex:texture_2d<f32>;
@group(0) @binding(2) var tap:sampler;
@compute @workgroup_size(8,8)
fn cs(@builtin(global_invocation_id) id:vec3u) {
  let uv=(vec2f(id.xy)+0.5)/128.0;
  let color=textureSampleLevel(tex,tap,uv,f32(id.z));
  let passAlpha=select(0.0,1.0,color.a>=128.0/255.0);
  pixels[(id.z*128u+id.y)*128u+id.x]=pack4x8unorm(vec4f(color.rgb,passAlpha));
}
