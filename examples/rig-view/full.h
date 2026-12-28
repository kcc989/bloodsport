// Optional full list against the same camera, light order and poses as --many.
static int full_bench(void) {
  CHECK(paint && gpu && shadow_size==512 && enabled("RIG_FULL"));
  enum { Width=512, Height=288 };
  Capture c=capture_open_options(Width,Height,false);
  LitPass p=pass_open(c,WGPUTextureFormat_RGBA8Unorm,Width,Height);
  CHECK(p.surface && p.additional);
  WGPULimits caps=WGPU_LIMITS_INIT;
  CHECK(wgpuDeviceGetLimits(c.device,&caps)==WGPUStatus_Success && !lit_full_limits(&caps));
  caps.maxUniformBufferBindingSize=11519;
  CHECK(lit_full_limits(&caps) && !lit_surface_limits(&caps));
  gfx_LitView v;
  for (unsigned n=64;n<=256;n*=4) {
    unsigned base=262144+2048+(n==64 ? 32768 : 65536)+768;
    for (unsigned pose=0;pose<(n==64 ? 5 : 2);pose++) {
      finish_flags=base+(pose==2 ? 64 : pose==3 ? 16384 : pose==4 ? 16448 : 0);
      CHECK(prepare(&v,pose==1 ? 0 : 90,1,Width,Height,0,true,pose==1 ? 1 : 0));
      CHECK(paint_bytes==1376+48*(n-16));
      LitDraw draw;
      CHECK(!lit_upload_morph(&p,c.queue,&draw,&full_packet,paint_bytes-48,vertices,64,joints,48*nj,weights,2));
      gfx_FullFrame bad=full_packet;
      bad.extra[n-17][4]=NAN;
      CHECK(!lit_upload_morph(&p,c.queue,&draw,&bad,paint_bytes,vertices,64,joints,48*nj,weights,2));
      WGPUCommandEncoder enc=wgpuDeviceCreateCommandEncoder(c.device,NULL);
      CHECK(encode(&p,c,enc,c.view,&v));
      static unsigned char original[Width*Height*4];
      memcpy(original,capture_read(c,enc),sizeof original);
      wgpuBufferUnmap(c.readback);
      many_save("full",n,0,pose,original,sizeof original);
      if (!pose) {
        enc=wgpuDeviceCreateCommandEncoder(c.device,NULL);
        CHECK(lit_redraw(&p,c.queue,enc,c.view,&v.camera,64));
        CHECK(!memcmp(original,capture_read(c,enc),sizeof original));
        wgpuBufferUnmap(c.readback);
        for (unsigned sample=0;sample<4;sample++) {
          uint64_t t=monotonic_ns();
          for (unsigned i=0;i<100;i++)
            CHECK(rig_full(&surface_packet,1,&full_packet,1,finish_flags)==paint_bytes);
          uint64_t start=monotonic_ns();
          enc=wgpuDeviceCreateCommandEncoder(c.device,NULL);
          CHECK(encode(&p,c,enc,c.view,&v));
          uint64_t done=finish(c,enc);
          printf("full %u %zu %.6f %.6f\n",n,p.frame_bytes,(start-t)/1e5,(done-start)/1e6);
          fflush(stdout);
        }
      }
    }
  }
  lit_close(&p);
  lit_close(&p);
  capture_close(c);
  return 0;
}
