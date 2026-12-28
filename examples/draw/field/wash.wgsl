@group(0) @binding(0) var<uniform> paint:vec4u;
struct Pair { @location(0) base:vec4f, @location(1) accent:vec4f }
@vertex fn vs(@builtin(vertex_index) i:u32) -> @builtin(position) vec4f {
  let p=array<vec2f,3>(vec2f(-1,-1),vec2f(3,-1),vec2f(-1,3))[i];
  return vec4f(p,bitcast<f32>(paint.y),1);
}
@fragment fn fs() -> Pair {
  let c=unpack4x8unorm(paint.x).wzyx;
  return Pair(c,c.gbra);
}
