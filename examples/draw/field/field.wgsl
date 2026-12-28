// Two sources interfere. A read-only fragment binding sees the completed grid.
@group(0) @binding(0) var<uniform> input: vec4u;
@group(0) @binding(1) var<storage,read_write> cells: array<u32>;
@compute @workgroup_size(8,8)
fn cs(@builtin(global_invocation_id) id: vec3u) {
  if any(id.xy>=input.zw) { return; }
  let p=vec2i(id.xy);
  let a=p-vec2i(input.xy);
  let b=p-vec2i(input.zw-input.xy);
  let ring=((a.x*a.x+a.y*a.y)/1450+(b.x*b.x+b.y*b.y)/2500)%17;
  var color=select(0u,1u,ring>7);
  if ring==0 || ring==8 {color=2u;}
  if a.x*a.x+a.y*a.y<200 || b.x*b.x+b.y*b.y<200 {color=3u;}
  cells[id.y*input.z+id.x]=color;
}
