struct Shape { geometry:vec4u, reserved:vec4u }
@group(0) @binding(0) var<uniform> ink:vec4u;
@group(0) @binding(1) var<uniform> shape:Shape;
@vertex fn vs(@location(0) p:vec2f,@builtin(instance_index) i:u32) -> @builtin(position) vec4f {
  let g=shape.geometry;
  let q=p*vec2f(g.xy)+vec2f(160.0*(f32(i)-1.0),f32(g.z));
  return vec4f(q/vec2f(256,160),f32(g.w)*0.1,1);
}
@fragment fn fs() -> @location(0) vec4f {
  return unpack4x8unorm(ink.x|shape.reserved.x);
}
