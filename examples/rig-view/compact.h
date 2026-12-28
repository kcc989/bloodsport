// Included by native.c so the benchmark uses the normal device, asset and pass code.
static int compact_bench(void) {
  enum { Width=384, Height=216, Capacity=1000 };
  CHECK(morph && !directions && gpu && nv==3716 && nj==41);
  static gfx_Joint palette[Capacity*41];
  static float factors[Capacity*2];
  static gfx_Sphere phases[120], spheres[Capacity];
  static uint32_t ids[Capacity];
  static unsigned char reference[Width*Height*4];
  gfx_LitView view;
  CHECK(prepare(&view,0,1,Width,Height,0,true,0));
  uint64_t start=monotonic_ns();
  CHECK(rig_bounds(bytes,file_size,phases,120));
  printf("bounds_ms %.3f\n",(monotonic_ns()-start)/1e6);
  Capture c=capture_open(Width,Height);
  LitAtlas atlas={pixels,1024,1024,sizeof pixels};
  LitPass p=lit_morph_open(c.device,c.queue,WGPUTextureFormat_RGBA8Unorm,Width,Height,
      indices,ni,6,nv,Capacity,4,512,bind_rows,nv*48,nj,atlas,limits,offsets,nv*6);
  CHECK(p.surface);
  const unsigned cases[][2]={{50,50},{50,0},{200,20},{1000,50}};
  for (unsigned a=0;a<4;a++) {
    unsigned count=cases[a][0], nearby=cases[a][1];
    for (unsigned sample=0;sample<6;sample++) for (unsigned side=0;
        side<((!sample && count==200) ? 3u : 2u);side++) {
      unsigned compact=side^(sample%2);
      uint64_t before=monotonic_ns();
      CHECK(rig_compact(poses,120*41,curves,240,phases,120,spheres,Capacity,ids,Capacity,
          palette,Capacity*41,factors,Capacity*2,&view,1,count,nearby,sample*23,compact));
      uint64_t ready=monotonic_ns();
      unsigned n=view.instances;
      CHECK(n==(compact ? nearby+(compact==1 && nearby && nearby<count) : count));
      WGPUCommandEncoder enc=wgpuDeviceCreateCommandEncoder(c.device,NULL);
      LitDraw draw;
      CHECK(lit_upload_morph(&p,c.queue,&draw,&view,sizeof view,vertices,64,palette,48ull*n*nj,factors,2*n));
      CHECK(lit_deform(&p,enc,draw) && lit_draw(&p,enc,draw,true,NULL) && lit_draw(&p,enc,draw,false,c.view));
      if (sample) {
        uint64_t done=finish(c,enc);
        printf("sample %u %u %u %u %u %zu %.6f %.6f\n",count,nearby,sample,compact,n,
               p.frame_bytes,(ready-before)/1e6,(done-before)/1e6);
      } else {
        const unsigned char *frame=capture_read(c,enc);
        if (compact==2) {
          size_t changed=0;
          for (size_t i=0;i<sizeof reference;i+=4)
            if (abs((int)frame[i]-reference[i])>4) changed++;
          printf("lost_shadow_pixels %zu\n",changed);
          CHECK(changed>10);
        } else if (compact) CHECK(!memcmp(reference,frame,sizeof reference));
        else {
          memcpy(reference,frame,sizeof reference);
          char path[80];
          snprintf(path,sizeof path,"compact-%u-%u.rgba",count,nearby);
          FILE *out=fopen(path,"wb");
          CHECK(out && fwrite(frame,1,sizeof reference,out)==sizeof reference && !fclose(out));
        }
        wgpuBufferUnmap(c.readback);
        // Validate every GPU-deformed point, including the rejected rows.
        if (!compact) {
          size_t length=16ull*n*nv;
          gfx_LitVertex *points=malloc(length);
          CHECK(points && capture_buffer(c,p.vertices,0,points,length,64u<<20));
          for (unsigned i=0;i<n;i++) for (unsigned j=0;j<nv;j++) {
            float d=0;
            for (unsigned axis=0;axis<3;axis++) {
              float delta=points[i*nv+j].position[axis]-spheres[i].center[axis];
              d+=delta*delta;
            }
            CHECK(d<=spheres[i].radius*spheres[i].radius);
          }
          free(points);
        }
      }
      fflush(stdout);
    }
  }
  lit_close(&p);
  capture_close(c);
  return 0;
}
