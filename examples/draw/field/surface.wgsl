@group(0) @binding(0) var<uniform> control:vec4u;
@group(1) @binding(0) var tiles:texture_2d<f32>;
@group(1) @binding(1) var ink:sampler;
struct Varying {
  @builtin(position) pos:vec4f,
  @location(0) uv:vec2f,
}
@vertex fn vs(@location(0) p:vec3f,@location(1) uv:vec2f) -> Varying {
  return Varying(vec4f(p,1),uv);
}
@fragment fn fs(v:Varying) -> @location(0) vec4f {
  let texel=textureSample(tiles,ink,v.uv);
  if v.pos.z<0.5 {
    let tint=select(vec3f(248,123,72),vec3f(244,212,128),control.x>0);
    return vec4f(select(tint/255,vec3f(1,1,0.94),texel.g>0.6),1);
  }
  return texel;
}
