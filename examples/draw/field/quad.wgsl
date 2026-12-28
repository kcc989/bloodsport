@group(0) @binding(0) var<uniform> paint:vec4u;
struct Pair { @location(0) base:vec4f, @location(1) accent:vec4f }
@vertex fn vs(@location(0) p:vec2f) -> @builtin(position) vec4f {
  return vec4f(p,bitcast<f32>(paint.y),1);
}
@fragment fn fs() -> Pair {
  let c=unpack4x8unorm(paint.x).wzyx;
  return Pair(c,c.gbra);
}
