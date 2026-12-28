@group(0) @binding(0) var<storage,read_write> rows:array<vec4u>;
@group(0) @binding(1) var palette:texture_2d_array<f32>;
@group(0) @binding(2) var value:texture_2d<f32>;
@group(0) @binding(3) var tint:texture_2d<f32>;
@compute @workgroup_size(1)
fn cs() {
  let ink=textureLoad(palette,vec2i(0),i32(rows[0].x),i32(rows[0].x));
  let g=textureLoad(value,vec2i(0),0).r;
  let accent=textureLoad(tint,vec2i(0),0);
  rows[0]=vec4u(pack4x8unorm(ink),0,0,0);
  rows[1]=vec4u(pack4x8unorm(vec4f(accent.r,g,accent.b,1)),0,0,0);
  rows[2]=vec4u(72,108,0,8);
  rows[3]=vec4u(68,80,44,2);
}
