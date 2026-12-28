@group(0) @binding(0) var<uniform> control:vec4u;
@group(0) @binding(1) var tiles:texture_storage_2d<rgba8unorm,write>;
@compute @workgroup_size(8,8)
fn cs(@builtin(global_invocation_id) gid:vec3u) {
  if any(gid.xy>=textureDimensions(tiles)) { return; }
  let p=gid.xy+vec2u(control.x,0);
  let stripe=(p.x+p.y)%16u;
  let grid=(p.x/16u+p.y/16u)%2u;
  var ink=select(vec3f(13,22,40),vec3f(36,78,114),grid==1);
  if stripe<3 { ink=vec3f(60,196,178); }
  textureStore(tiles,vec2i(gid.xy),vec4f(ink/255,1));
}
