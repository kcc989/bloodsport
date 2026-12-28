@group(0) @binding(0) var tex:texture_2d<f32>;
@group(0) @binding(1) var tap:sampler;
struct Corner { positionU:vec4f, normalV:vec4f, tangent:vec4f }
@group(0) @binding(2) var<storage,read> corners:array<Corner>;
struct Output {
  @builtin(position) position:vec4f,
  @location(0) uv:vec2f, @location(1) normal:vec3f, @location(2) tangent:vec4f
}
@vertex fn vs(@builtin(vertex_index) i:u32) -> Output {
  let v=corners[i];
  let p=v.positionU.xyz;
  return Output(vec4f(.85*p.x,.85*(p.y+.125),.5-p.z,1),vec2f(v.positionU.w,v.normalV.w),v.normalV.xyz,v.tangent);
}
@fragment fn fs(in:Output) -> @location(0) vec4f {
  let n=normalize(in.normal);
  let t=normalize(in.tangent.xyz-n*dot(n,in.tangent.xyz));
  let b=cross(n,t)*in.tangent.w;
  let map=2*textureSampleLevel(tex,tap,in.uv,0).xyz-1;
  let normal=normalize(mat3x3f(t,b,n)*map);
  return vec4f(.5+.5*normal,1);
}
