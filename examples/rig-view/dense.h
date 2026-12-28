// Measure the same camera sequence against full uploads. Each row is a
// single submission. Resolve per-pass timestamps outside the measured work.
static int dense_bench(bool moving,bool pixels_lod) {
  enum { Width=384, Height=216, Capacity=1000 };
  CHECK(morph && !directions && gpu && nv==3716 && nj==41);
  static gfx_Placement placed[Capacity+4];
  static gfx_Joint palette[Capacity*41];
  static float factors[Capacity*2];
  static gfx_Sphere phases[120], spheres[Capacity];
  static uint32_t ids[Capacity];
  gfx_LitView view;
  CHECK(prepare(&view,0,1,Width,Height,0,true,0));
  CHECK(rig_bounds(bytes,file_size,phases,120));
  Capture c=capture_open_options(Width,Height,true);
  LitAtlas atlas={pixels,1024,1024,sizeof pixels};
  const char *mode=pixels_lod?"pixels":moving?"moving":"dense";
  unsigned extra=pixels_lod ? 6213 : 0;
  if (extra) {
    memmove(indices+ni+extra,indices+ni,24);
    CHECK(read_asset("web/coarse.bin",(unsigned char *)(indices+ni),4*extra)==4*extra);
  }
  LitPass p=lit_morph_open(c.device,c.queue,WGPUTextureFormat_RGBA8Unorm,Width,Height,
      indices,ni+extra,6,nv,Capacity+moving,4,512,bind_rows,nv*48,nj,atlas,limits,offsets,nv*6);
  CHECK(p.surface);
  WGPUBuffer resolve=NULL;
  double period=0;
  if (wgpuDeviceHasFeature(c.device,WGPUFeatureName_TimestampQuery)) {
    WGPUQuerySetDescriptor d=WGPU_QUERY_SET_DESCRIPTOR_INIT;
    d.type=WGPUQueryType_Timestamp;
    d.count=6;
    p.timestamps=wgpuDeviceCreateQuerySet(c.device,&d);
    WGPUBufferDescriptor bd=WGPU_BUFFER_DESCRIPTOR_INIT;
    bd.usage=WGPUBufferUsage_QueryResolve | WGPUBufferUsage_CopySrc;
    bd.size=48;
    resolve=wgpuDeviceCreateBuffer(c.device,&bd);
    period=wgpuQueueGetTimestampPeriod(c.queue);
    CHECK(resolve && p.timestamps && isfinite(period) && period>0);
  }
  const unsigned counts[]={50,200,1000};
  for (unsigned a=0;a<3;a++) for (unsigned mixed=0;mixed<(moving ? 1 : 2);mixed++) {
    unsigned count=counts[a],nearby=mixed ? count/2 : count;
    uint32_t history[Capacity]={0};
    static unsigned char prior[Width*Height*4];
    for (unsigned sample=0;sample<4;sample++) for (unsigned side=0;side<(moving && !pixels_lod ? 3 : 2);side++) {
      bool local=moving && side<2;
      bool alternate=side<2 && (side^(sample%2));
      bool reuse=alternate && !moving;
      const void *stream=vertices;
      size_t length=64;
      unsigned fine=count;
      uint64_t before=monotonic_ns();
      if (local) {
        CHECK(rig_moving(poses,120*41,curves,240,phases,120,spheres,Capacity,ids,Capacity,
            palette,Capacity*41,factors,Capacity*2,&view,1,placed,Capacity,count,count,37+sample*11,pixels_lod || alternate)==count);
        if (pixels_lod) {
          const float distance[]={0,1.6f,7,0.25f};
          unsigned choice=rig_detail(&view,1,placed,count,history,count,distance[sample]);
          CHECK(choice && choice<=count+1);
          if (alternate) fine=choice-1;
        }
        memcpy(placed+count,vertices,64);
        stream=placed;
        length+=16*count;
      } else if (!reuse) {
        CHECK(rig_compact(poses,120*41,curves,240,phases,120,spheres,Capacity,ids,Capacity,
            palette,Capacity*41,factors,Capacity*2,&view,1,count,nearby,moving ? 37+sample*11 : 37,1));
      }
      if (!moving) view.camera.eye[0]=0.08f*sample;
      uint64_t ready=monotonic_ns();
      unsigned n=view.instances;
      CHECK(n==(moving && (pixels_lod || alternate) && count>120 ? 120 : nearby+mixed));
      LitDraw draw;
      WGPUCommandEncoder enc=wgpuDeviceCreateCommandEncoder(c.device,NULL);
      if (!sample && !reuse) {
        if (!a && !mixed && !side) CHECK(!lit_redraw(&p,c.queue,enc,c.view,&view.camera,64));
        CHECK(!lit_redraw(&p,c.queue,enc,c.view,&view.camera,63));
      }
      if (local && !sample) {
        uint32_t slot=placed[0].pose;
        placed[0].pose=n;
        CHECK(!lit_upload_morph(&p,c.queue,&draw,&view,sizeof view,stream,length,palette,48ull*n*nj,factors,2*n));
        placed[0].pose=slot;
      }
      if (!reuse) {
        CHECK(lit_upload_morph(&p,c.queue,&draw,&view,sizeof view,stream,length,palette,48ull*n*nj,factors,2*n));
        CHECK(draw.placed==(local ? count : 0));
        if (pixels_lod) {
          draw.fine_indices=ni;
          draw.fine_instances=fine;
          draw.fine_shadows=true;
          if (!sample) {
            LitDraw bad=draw;
            bad.fine_instances=count+1;
            CHECK(!lit_draw(&p,enc,bad,false,c.view));
          }
        }
      }
      uint64_t upload=monotonic_ns();
      if (reuse) CHECK(lit_redraw(&p,c.queue,enc,c.view,&view.camera,64));
      else {
        CHECK(!p.can_redraw);
        CHECK(lit_record(&p,enc,draw,c.view));
      }
      uint64_t encoded=monotonic_ns();
      if (resolve) wgpuCommandEncoderResolveQuerySet(enc,p.timestamps,reuse ? 4 : 0,reuse ? 2 : 6,resolve,0);
      uint64_t done=finish(c,enc);
      CHECK(p.frame_bytes==(reuse ? 64 : 112+length+1976*n));
      printf("%s %u %u %u %u %u %zu %.6f %.6f %.6f %.6f",mode,count,pixels_lod ? fine : nearby,sample,side==2 ? 2u : (unsigned)alternate,n,p.frame_bytes,
          (ready-before)/1e6,reuse ? 0.0 : (upload-ready)/1e6,(encoded-upload)/1e6,(done-before)/1e6);
      if (resolve) {
        uint64_t ticks[6]={0};
        CHECK(capture_buffer(c,resolve,0,ticks+(reuse ? 4 : 0),reuse ? 16 : 48,sizeof ticks));
        for (unsigned k=0;k<6;k+=2)
          printf(" %.6f",ticks[k+1]>ticks[k] ? (ticks[k+1]-ticks[k])*period/1e6 : -1.0);
      }
      puts("");
      fflush(stdout);
      const unsigned char *frame=capture_read(c,wgpuDeviceCreateCommandEncoder(c.device,NULL));
      // check_dense.py compares both native LOD captures and compositor images.
      if (side==2) {
        // The original world-space palette adds translation before weighting.
        // Bound the fraction of visibly different pixels from float rounding.
        unsigned changed=0;
        for (unsigned i=0;i<sizeof prior;i+=4) {
          for (unsigned j=0;j<3;j++) {
            int delta=(int)prior[i+j]-(int)frame[i+j];
            if (delta>1 || delta< -1) { changed++; break; }
          }
        }
        printf("world_delta %u %u %u\n",count,sample,changed);
        CHECK(changed*1000 <= Width*Height);
      } else if (!pixels_lod) {
        if (side) CHECK(!memcmp(prior,frame,sizeof prior));
        else memcpy(prior,frame,sizeof prior);
      }
      if (pixels_lod || (!alternate && side<2)) {
        char path[80];
        snprintf(path,sizeof path,"%s-%u-%u-%u%s.rgba",mode,count,nearby,sample,pixels_lod && alternate ? "-lod":"");
        FILE *out=fopen(path,"wb");
        CHECK(out && fwrite(frame,1,sizeof prior,out)==sizeof prior && !fclose(out));
      }
      wgpuBufferUnmap(c.readback);
    }
  }
  if (resolve) wgpuBufferRelease(resolve);
  if (p.timestamps) wgpuQuerySetRelease(p.timestamps);
  p.timestamps=NULL;
  lit_close(&p);
  capture_close(c);
  return 0;
}
