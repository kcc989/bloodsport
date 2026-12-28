import {readRGBA8} from "./readback.js";
// Single-sample RGBA8 scene color shared by a caller's full-screen passes.
// The caller supplies WGSL, owns the device, and submits rendering commands.
export async function postTarget(device,format,code,entries) {
  if (!Array.isArray(entries) || !entries.length || entries.length>16 ||
      !entries.every(name=>typeof name==="string" && name.length)) throw RangeError("Entry points");
  const module=device.createShaderModule({code});
  const pipelines=await Promise.all(entries.map(entryPoint=>device.createRenderPipelineAsync({
    layout:"auto",vertex:{module,entryPoint:"screen"},
    fragment:{module,entryPoint,targets:[{format}]},
  })));
  let texture,view,groups,closed=false,reading=false;
  return {
    resize(width,height) {
      if (closed || ![width,height].every(x=>Number.isSafeInteger(x) && x>=0 &&
          x<=device.limits.maxTextureDimension2D)) throw RangeError("Invalid extent");
      if (!width || !height) return false;
      if (texture?.width===width && texture.height===height) return true;
      const next=device.createTexture({size:[width,height],format:"rgba8unorm",
        usage:GPUTextureUsage.RENDER_ATTACHMENT|GPUTextureUsage.TEXTURE_BINDING|GPUTextureUsage.COPY_SRC});
      const source=next.createView();
      try {
        groups=pipelines.map(p=>device.createBindGroup({layout:p.getBindGroupLayout(0),
          entries:[{binding:0,resource:source}]}));
      } catch(error) {next.destroy(); throw error;}
      texture?.destroy();
      texture=next;
      view=source;
      return true;
    },
    get view() {
      if (closed || !view) throw Error("Inactive target");
      return view;
    },
    encode(encoder,output,stage=0) {
      if (closed || !view || !output || output===view || !Number.isInteger(stage) ||
          stage<0 || stage>=pipelines.length) throw RangeError("Invalid post pass");
      const pass=encoder.beginRenderPass({colorAttachments:[{
        view:output,loadOp:"clear",storeOp:"store",clearValue:[0,0,0,1],
      }]});
      pass.setPipeline(pipelines[stage]);
      pass.setBindGroup(0,groups[stage]);
      pass.draw(3);
      pass.end();
    },
    // Call after submission. Budget covers padded GPU staging, result is tight.
    async read(limit) {
      if (closed || !texture || reading) throw Error("Inactive or busy");
      reading=true;
      try {return await readRGBA8(device,texture,limit);}
      finally {reading=false;}
    },
    close() {
      if (closed) return;
      closed=true;
      texture?.destroy();
      texture=view=groups=null;
      pipelines.length=0;
    },
  };
}
