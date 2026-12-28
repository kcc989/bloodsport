// Call after submission. Return tight RGBA8 rows from a copy-source texture.
export async function readRGBA8(device,texture,limit) {
  if (texture.format!=="rgba8unorm" || !(texture.usage & GPUTextureUsage.COPY_SRC))
    throw Error("Expected a copyable RGBA8 source");
  const {width,height}=texture;
  const row=width*4, pitch=Math.ceil(row/256)*256, size=pitch*height;
  if (!Number.isSafeInteger(limit) || size>limit || size>device.limits.maxBufferSize)
    throw RangeError("Readback budget");
  const buffer=device.createBuffer({size,usage:GPUBufferUsage.COPY_DST|GPUBufferUsage.MAP_READ});
  try {
    const encoder=device.createCommandEncoder();
    encoder.copyTextureToBuffer({texture},{buffer,bytesPerRow:pitch},[width,height]);
    device.queue.submit([encoder.finish()]);
    await buffer.mapAsync(GPUMapMode.READ);
    const src=new Uint8Array(buffer.getMappedRange()), rgba=new Uint8Array(row*height);
    for (let y=0;y<height;y++) rgba.set(src.subarray(y*pitch,y*pitch+row),row*y);
    buffer.unmap();
    return {width,height,rgba};
  } finally {buffer.destroy();}
}
