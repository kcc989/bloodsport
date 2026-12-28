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
  // All discrete phases of the single-instance rig must fit the selected
  // world volumes. Check every indexed CPU vertex including morph motion.
  static float xyz[Rows*10];
  float boxes[3][2][3];
  CHECK(rig_receiver_bounds(&boxes[0][0][0],18)==18);
  many_save("boxes",0,0,0,boxes,sizeof boxes);
  for (unsigned tick=0;tick<120;tick++) {
    CHECK(rig_reference(bytes,file_size,tick,xyz,Rows*10)==nv);
    for (unsigned j=0;j<ni;j++) for (unsigned axis=0;axis<3;axis++) {
      unsigned group=j>=3564 && j<9588 ? 1 : 2;
      float x=xyz[3*indices[j]+axis];
      if (!(x>=boxes[group][0][axis] && x<=boxes[group][1][axis])) {
        fprintf(stderr,"phase %u group %u axis %u outside at %g\n",tick,group,axis,x);
        return 1;
      }
    }
  }
  for (unsigned n=64;n<=256;n*=4) {
    for (unsigned pose=0;pose<2;pose++) for (unsigned sample=0;sample<=5;sample++) {
      for (unsigned i=0;i<4;i++) {
        bool grouped=((i/2+sample)%2)!=0;
        unsigned budget=(sample+i)%2 ? 16 : 4;
        finish_flags=(grouped ? 131072 : 0)+2048+(n==64 ? 32768 : 65536)+(budget==4 ? 768 : 1280);
        CHECK(prepare(&v,pose ? 0 : 90,1,Width,Height,0,true,pose ? 1 : 0));
        CHECK(v.instances==1 && paint_bytes==(grouped ? 2944 : 1376));
        if (sample) {
          uint64_t t=monotonic_ns();
          for (unsigned j=0;j<100;j++) {
            if (grouped) CHECK(rig_receivers(&surface_packet,1,&receiver_packet,1,finish_flags)==2944);
            else CHECK(rig_lamps(&surface_packet,1,&lamp_packet,1,finish_flags)==592+48*budget);
          }
          uint64_t start=monotonic_ns();
          WGPUCommandEncoder enc=wgpuDeviceCreateCommandEncoder(c.device,NULL);
          CHECK(encode(&p,c,enc,c.view,&v));
          uint64_t done=finish(c,enc);
          printf("%s %u %u %u %.6f %.6f\n",grouped ? "groups" : "many",n,budget,pose,(start-t)/1e5,(done-start)/1e6);
        } else {
          if (grouped) {
            many_save("packet",n,budget,pose,&receiver_packet,sizeof receiver_packet);
            LitDraw bad;
            gfx_ReceiverFrame invalid=receiver_packet;
            invalid.groups[2]=invalid.groups[0];
            CHECK(!lit_upload_morph(&p,c.queue,&bad,&invalid,sizeof invalid,vertices,64,joints,48*nj,weights,2));
            invalid=receiver_packet;
            invalid.lights[0][0]+=1;
            CHECK(!lit_upload_morph(&p,c.queue,&bad,&invalid,sizeof invalid,vertices,64,joints,48*nj,weights,2));
          } else many_save("selected",n,budget,pose,lamp_packet.lights,48*budget);
          WGPUCommandEncoder enc=wgpuDeviceCreateCommandEncoder(c.device,NULL);
          CHECK(encode(&p,c,enc,c.view,&v));
          many_save(grouped ? "ranges" : "rgb",n,budget,pose,capture_read(c,enc),Width*Height*4);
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
