// Drive two independent histories through identical changing poses and
// camera orbits. Keep readback and comparison outside completion timings.
static int reuse_bench(void) {
  CHECK(gpu && !knight && !shell && nj==11 && shadow_size==1024);
  Capture c=capture_open_options(W,H,true);
  LitPass passes[2];
  RigHistory history={0};
  WGPUBuffer resolve[2];
  double period[2];
  for (unsigned i=0;i<2;i++) {
    passes[i]=pass_open(c,WGPUTextureFormat_RGBA8Unorm,W,H);
    CHECK(passes[i].surface);
    resolve[i]=begin_ticks(c,&passes[i],&period[i]);
  }
  static unsigned char reference[W*H*4],prior[W*H*4];
  for (unsigned n=1;n<=50;n=n==1?10:n*5) {
    for (unsigned step=0;step<=14;step++) for (unsigned side=0;side<2;side++) {
      unsigned use=side^(step&1);
      LitPass *p=&passes[use];
      unsigned tick=step<=7 ? step*6 : 42;
      float orbit=step<=7 ? 0 : (step-7)/16.f;
      gfx_LitView view;
      uint64_t start=monotonic_ns();
      CHECK(prepare(&view,tick,n,W,H,orbit,true,0) && view.instances==n);
      uint64_t prepared=monotonic_ns();
      WGPUCommandEncoder enc=wgpuDeviceCreateCommandEncoder(c.device,NULL);
      if (use) CHECK(rig_present(&history,p,c,enc,c.view,&view,tick,n));
      else CHECK(encode(p,c,enc,c.view,&view));
      uint64_t encoded=monotonic_ns();
      bool camera=use && step>7;
      if (resolve[use])
        wgpuCommandEncoderResolveQuerySet(enc,p->timestamps,camera?4:0,camera?2:6,resolve[use],0);
      uint64_t done=finish(c,enc);
      CHECK(p->frame_bytes==(camera ? 64 : 48*nj*n+(use && step ? 0 : 176)));
      printf("reuse %u %u %u %zu %.6f %.6f %.6f",n,step,use,p->frame_bytes,
             (prepared-start)/1e6,(encoded-prepared)/1e6,(done-start)/1e6);
      if (resolve[use]) {
        uint64_t ticks[6]={0};
        CHECK(capture_buffer(c,resolve[use],0,ticks+(camera?4:0),camera?16:48,sizeof ticks));
        for (unsigned k=0;k<6;k+=2)
          printf(" %.6f",ticks[k+1]>ticks[k] ? (ticks[k+1]-ticks[k])*period[use]/1e6 : -1.);
      }
      puts("");
      const unsigned char *image=capture_read(c,wgpuDeviceCreateCommandEncoder(c.device,NULL));
      if (!side) memcpy(reference,image,sizeof reference);
      else {
        CHECK(!memcmp(reference,image,sizeof reference));
        CHECK(!step || memcmp(prior,image,sizeof prior));
        memcpy(prior,image,sizeof prior);
        char name[96];
        snprintf(name,sizeof name,"reuse-%u-%u.rgba",n,step);
        FILE *f=fopen(name,"wb");
        CHECK(f && fwrite(image,1,sizeof prior,f)==sizeof prior && fclose(f)==0);
      }
      wgpuBufferUnmap(c.readback);
    }
  }
  LitPass *p=&passes[1];
  WGPUCommandEncoder enc=wgpuDeviceCreateCommandEncoder(c.device,NULL);
  size_t bytes=48*nj*50;
  CHECK(!lit_repose(p,c.queue,enc,c.view,joints,bytes-4));
  CHECK(!lit_repose(p,NULL,enc,c.view,joints,bytes));
  p->frame_limit=bytes-1;
  CHECK(!lit_repose(p,c.queue,enc,c.view,joints,bytes));
  p->frame_limit=limits.frame;
  CHECK(lit_resize(p,c.device,W,H));
  CHECK(!lit_repose(p,c.queue,enc,c.view,joints,bytes));
  wgpuCommandEncoderRelease(enc);
  for (unsigned i=0;i<2;i++) {
    end_ticks(&passes[i],resolve[i]);
    lit_close(&passes[i]);
  }
  capture_close(c);
  return 0;
}
