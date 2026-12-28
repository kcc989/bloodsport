// The debug mask and CPU pose are compared independently in check_spot.py.
static void spot_save(const char *name,const void *data,size_t size) {
  char path[128];
  snprintf(path,sizeof path,"spot/%s",name);
  FILE *file=fopen(path,"wb");
  CHECK(file && fwrite(data,1,size,file)==size && !fclose(file));
}

static int spot_bench(void) {
  CHECK(paint && gpu && shadow_size==512 && sizeof spot_packet==1376);
  Capture c=capture_open_options(W,H,false);
  LitPass p=pass_open(c,WGPUTextureFormat_RGBA8Unorm,W,H);
  gfx_LitView view;
  enum { Stage=2048, Four=Stage+768, Mirror=4096, Debug=8192, Bypass=16384 };
  const struct { const char *name; unsigned flags,tick; } frames[]={
    {"left.rgba",Four,90},{"mask-left.rgba",Four+Debug,90},
    {"mask-right.rgba",Four+Debug+Mirror,90},{"right.rgba",Four+Mirror,90},
    {"mask-step.rgba",Four+Debug+Mirror,0},{"step.rgba",Four+Mirror,0},
    {"fog.rgba",Four+Mirror+64,0},{"bypass.rgba",Four+Bypass,90},
    {"off.rgba",Four+Bypass,90}
  };
  spot_save("indices.bin",indices,ni*4);
  for (unsigned i=0;i<sizeof frames/sizeof *frames;i++) {
    finish_flags=frames[i].flags;
    CHECK(prepare(&view,frames[i].tick,1,W,H,0,strcmp(frames[i].name,"off.rgba")!=0,0));
    if (!i) {
      LitDraw draw;
      gfx_SpotFrame bad=spot_packet;
      bad.projection[0]=0;
      CHECK(!lit_upload_morph(&p,c.queue,&draw,&bad,sizeof bad,vertices,64,joints,48*nj,weights,2));
      bad=spot_packet;
      bad.projection[3]=2;
      CHECK(!lit_upload_morph(&p,c.queue,&draw,&bad,sizeof bad,vertices,64,joints,48*nj,weights,2));
    }
    WGPUCommandEncoder enc=wgpuDeviceCreateCommandEncoder(c.device,NULL);
    CHECK(encode(&p,c,enc,c.view,&view));
    const unsigned char *rgba=capture_read(c,enc);
    spot_save(frames[i].name,rgba,W*H*4);
    static unsigned char original[W*H*4];
    memcpy(original,rgba,sizeof original);
    wgpuBufferUnmap(c.readback);
    enc=wgpuDeviceCreateCommandEncoder(c.device,NULL);
    CHECK(lit_redraw(&p,c.queue,enc,c.view,&view.camera,64));
    CHECK(!memcmp(original,capture_read(c,enc),sizeof original));
    wgpuBufferUnmap(c.readback);
    if (i==0 || i==4) {
      static float reference[Rows*10];
      CHECK(rig_reference(bytes,file_size,frames[i].tick,reference,Rows*10)==nv);
      spot_save(i ? "pose-0.bin" : "pose-90.bin",reference,12*nv);
    }
  }
  const unsigned counts[]={1,4,16}, presets[]={2,3,5};
  for (unsigned i=0;i<3;i++) for (unsigned sample=0;sample<7;sample++) for (unsigned j=0;j<2;j++) {
    unsigned enabled=(sample+j)%2;
    finish_flags=Stage+256*presets[i]+(enabled ? 0 : Bypass);
    CHECK(prepare(&view,90,1,W,H,0,true,0));
    uint64_t start=monotonic_ns();
    WGPUCommandEncoder enc=wgpuDeviceCreateCommandEncoder(c.device,NULL);
    CHECK(encode(&p,c,enc,c.view,&view));
    uint64_t done=finish(c,enc);
    if (sample) printf("spot %u %u %u %.6f\n",counts[i],sample,enabled,(done-start)/1e6);
  }
  lit_close(&p);
  lit_close(&p);
  capture_close(c);
  return 0;
}
