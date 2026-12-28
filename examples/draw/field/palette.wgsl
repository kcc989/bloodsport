@group(0) @binding(0) var<storage,read> cells: array<u32>;
@group(0) @binding(1) var palette: texture_2d<f32>;
@group(0) @binding(2) var ink: sampler;
@vertex fn vs(@builtin(vertex_index) i:u32) -> @builtin(position) vec4f {
  return vec4f(array<vec2f,3>(vec2f(-1,-1),vec2f(3,-1),vec2f(-1,3))[i],0,1);
}
@fragment fn fs(@builtin(position) p:vec4f) -> @location(0) vec4f {
  let cell=cells[u32(p.y)*640+u32(p.x)];
  return textureSampleLevel(palette,ink,vec2f((f32(cell)+0.5)/4.0,0.5),0);
}
