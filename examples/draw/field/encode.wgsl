@group(0) @binding(0) var woven:texture_2d<f32>;
@vertex fn vs(@builtin(vertex_index) i:u32) -> @builtin(position) vec4f {
  return vec4f(array<vec2f,3>(vec2f(-1,-1),vec2f(3,-1),vec2f(-1,3))[i],0,1);
}
@fragment fn fs(@builtin(position) p:vec4f) -> @location(0) vec4f {
  let color=textureLoad(woven,vec2i(p.xy),0);
  return vec4f(gfx_to_srgb(color.rgb),color.a);
}
