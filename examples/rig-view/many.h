// Exercise the regular adapter. The wide reference is isolated in check_many.py.
static void many_save(const char *name,unsigned sources,unsigned budget,unsigned pose,
                      const void *data,size_t bytes_count) {
  char path[100];
  snprintf(path,sizeof path,"many/%s-%u-%u-%u.bin",name,sources,budget,pose);
  FILE *f=fopen(path,"wb");
  CHECK(f && fwrite(data,1,bytes_count,f)==bytes_count && !fclose(f));
}

static int many_bench(void) {
  CHECK(paint && gpu && shadow_size==512);
  enum { Width=512, Height=288 };
  Capture c=capture_open_options(Width,Height,false);
  LitPass p=pass_open(c,WGPUTextureFormat_RGBA8Unorm,Width,Height);
  gfx_LitView v;
  for (unsigned n=64;n<=256;n*=4) {
    for (unsigned pose=0;pose<2;pose++) for (unsigned sample=0;sample<=5;sample++) {
      for (unsigned i=0;i<2;i++) {
        unsigned budget=(sample+i)%2 ? 16 : 4;
        finish_flags=2048+(n==64 ? 32768 : 65536)+(budget==4 ? 768 : 1280);
        CHECK(prepare(&v,pose ? 0 : 90,1,Width,Height,0,true,pose ? 1 : 0));
        CHECK(v.instances==1 && paint_bytes==1376);
        if (sample) {
          uint64_t t=monotonic_ns();
          for (unsigned j=0;j<100;j++)
            CHECK(rig_lamps(&surface_packet,1,&lamp_packet,1,finish_flags)==592+48*budget);
          uint64_t start=monotonic_ns();
          WGPUCommandEncoder enc=wgpuDeviceCreateCommandEncoder(c.device,NULL);
          CHECK(encode(&p,c,enc,c.view,&v));
          uint64_t done=finish(c,enc);
          printf("many %u %u %u %.6f %.6f\n",n,budget,pose,(start-t)/1e5,(done-start)/1e6);
        } else {
          many_save("selected",n,budget,pose,lamp_packet.lights,48*budget);
          WGPUCommandEncoder enc=wgpuDeviceCreateCommandEncoder(c.device,NULL);
          CHECK(encode(&p,c,enc,c.view,&v));
          many_save("rgb",n,budget,pose,capture_read(c,enc),Width*Height*4);
          wgpuBufferUnmap(c.readback);
        }
      }
    }
    float all[256][12];
    for (unsigned j=0;j<n/16;j++) {
      CHECK(rig_source(&surface_packet,1,&lamp_packet,1,finish_flags,j+1)==1360);
      memcpy(all+16*j,lamp_packet.lights,sizeof lamp_packet.lights);
    }
    many_save("all",n,0,0,all,48*n);
  }
  lit_close(&p);
  capture_close(c);
  return 0;
}
