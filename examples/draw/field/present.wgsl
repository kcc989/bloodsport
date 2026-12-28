@group(0) @binding(0) var woven:texture_2d<f32>;
@group(0) @binding(1) var sky:texture_cube<f32>;
@group(0) @binding(2) var nearest:sampler;
@vertex fn vs(@builtin(vertex_index) i:u32) -> @builtin(position) vec4f {
  return vec4f(array<vec2f,3>(vec2f(-1,-1),vec2f(3,-1),vec2f(-1,3))[i],0,1);
}
@fragment fn fs(@builtin(position) p:vec4f) -> @location(0) vec4f {
  let pos=vec2i(p.xy)/2;
  if (pos.x<8 || pos.x>=248 || pos.y<8 || pos.y>=152) {
    let directions=array<vec3f,6>(vec3f(1,0,0),vec3f(-1,0,0),vec3f(0,1,0),
                                   vec3f(0,-1,0),vec3f(0,0,1),vec3f(0,0,-1));
    return textureSampleLevel(sky,nearest,directions[pos.x*6/256],0);
  }
  return textureLoad(woven,pos,0);
}
