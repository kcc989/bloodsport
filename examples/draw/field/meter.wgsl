// Instrumentation only. One pair of linear RGBA16F texels per pixel.
@group(0) @binding(0) var scene:texture_2d<f32>;
@group(0) @binding(1) var result:texture_2d<f32>;
@group(0) @binding(2) var<storage,read_write> records:array<vec4u>;
@compute @workgroup_size(8,8) fn cs(@builtin(global_invocation_id) id:vec3u) {
    let size=textureDimensions(scene);
    if any(id.xy>=size) { return; }
    let s=textureLoad(scene,id.xy,0);
    let r=textureLoad(result,id.xy,0);
    records[id.y*size.x+id.x]=vec4u(pack2x16float(s.rg),pack2x16float(s.ba),pack2x16float(r.rg),pack2x16float(r.ba));
}
