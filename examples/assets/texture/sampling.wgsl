@group(0) @binding(0) var<storage,read_write> results:array<vec4f>;
@group(0) @binding(1) var tex:texture_2d<f32>;
@group(0) @binding(2) var tap:sampler;
@compute @workgroup_size(1)
fn cs(@builtin(global_invocation_id) id:vec3u) {
  let uv=array<vec2f,5>(vec2f(0),vec2f(1),vec2f(.5),vec2f(.125,.375),vec2f(.75,.25));
  for(var i=0u;i<5u;i++) {
    results[id.x*5u+i]=textureSampleLevel(tex,tap,uv[i],f32(id.x));
  }
}
