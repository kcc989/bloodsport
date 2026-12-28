@group(0) @binding(0) var base:texture_2d<f32>;
@group(0) @binding(1) var accent:texture_2d<f32>;
@group(0) @binding(2) var woven:texture_storage_2d<rgba8unorm,write>;
@group(0) @binding(3) var z:texture_depth_2d;
@compute @workgroup_size(8,8)
fn cs(@builtin(global_invocation_id) id:vec3u) {
  let p=vec2i(id.xy);
  let spacing=select(3,2,textureLoad(z,p,0)<0.375);
  let stripe=((p.x+p.y)/spacing)%5==0;
  textureStore(woven,p,select(textureLoad(base,p,0),textureLoad(accent,p,0),stripe));
}
