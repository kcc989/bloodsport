// Deterministic input and optional completion timing for the shared rig ABI.
#define _POSIX_C_SOURCE 200809L
#include "robot.h"

static uint64_t finish(Capture c, WGPUCommandEncoder enc) {
  WGPUCommandBuffer cmd = wgpuCommandEncoderFinish(enc, NULL);
  wgpuQueueSubmit(c.queue, 1, &cmd);
  wgpuCommandBufferRelease(cmd);
  wgpuCommandEncoderRelease(enc);
  wgpuDevicePoll(c.device, true, NULL);
  return monotonic_ns();
}

static void profile(Capture c, LitPass *pass, unsigned n) {
  CHECK(gpu && !studio);
  for (unsigned i=0; i<25; ++i) {
    gfx_LitView view;
    LitDraw draw;
    uint64_t start = monotonic_ns();
    CHECK(prepare(&view, i*3, n, W, H, 0, true, 0) && view.instances == n);
    uint64_t prepared = monotonic_ns();
    CHECK(lit_upload(pass, c.queue, &draw, &view, sizeof view, vertices, 64, joints, 48ull*nj*n));
    uint64_t uploaded = finish(c, wgpuDeviceCreateCommandEncoder(c.device, NULL));
    WGPUCommandEncoder enc = wgpuDeviceCreateCommandEncoder(c.device, NULL);
    CHECK(lit_deform(pass, enc, draw));
    uint64_t skinned = finish(c, enc);
    enc = wgpuDeviceCreateCommandEncoder(c.device, NULL);
    CHECK(lit_draw(pass, enc, draw, true, NULL));
    uint64_t shadow = finish(c, enc);
    enc = wgpuDeviceCreateCommandEncoder(c.device, NULL);
    CHECK(lit_draw(pass, enc, draw, false, c.view));
    uint64_t shaded = finish(c, enc);
    if (i>=5) printf("stages %u %zu %zu %.6f %.6f %.6f %.6f %.6f\n", n,
        pass->initial_bytes, pass->frame_bytes, (prepared-start)/1e6, (uploaded-prepared)/1e6,
        (skinned-uploaded)/1e6, (shadow-skinned)/1e6, (shaded-shadow)/1e6);
  }
}

#include "timer.h"
#include "reuse.h"
#include "compact.h"
#include "dense.h"
#include "spot.h"
#include "many.h"
#include "full.h"

int main(int argc, char **argv) {
  if (argc==2 && !strcmp(argv[1],"--reuse")) { load_rig(); return reuse_bench(); }
  if (argc==2 && !strcmp(argv[1],"--full")) { load_rig(); return full_bench(); }
  if (argc==2 && !strcmp(argv[1],"--many")) { load_rig(); return many_bench(); }
  if (argc==2 && !strcmp(argv[1],"--spot")) { load_rig(); return spot_bench(); }
  if (argc==2 && !strcmp(argv[1],"--compact")) { load_rig(); return compact_bench(); }
  if (argc==2 && !strcmp(argv[1],"--crowd")) {
    load_rig();
    return dense_bench(true,false,true);
  }
  if (argc==2 && (!strcmp(argv[1],"--dense") || !strcmp(argv[1],"--moving") || !strcmp(argv[1],"--pixels"))) {
    load_rig();
    return dense_bench(strcmp(argv[1],"--dense")!=0,!strcmp(argv[1],"--pixels"),false);
  }
  if (argc==2 && !strcmp(argv[1],"--dynamic")) { load_rig(); return dynamic_bench(); }
  bool bench = argc == 2 && !strcmp(argv[1], "--bench");
  bool stream = argc == 2 && !strcmp(argv[1], "--stream");
  bool stages = argc == 2 && !strcmp(argv[1], "--stages");
  bool timer = argc == 2 && !strcmp(argv[1], "--timer");
  coverage = argc == 2 && !strcmp(argv[1], "--coverage");
  CHECK(argc == 1 || bench || stream || stages || timer || coverage);
  load_rig();
  gfx_LitView constants;
  CHECK(!rig_frame(bind_rows, nv, poses, frames*nj, vertices, nv+3, &constants, 1, 0, 1, W, H, 0, 1));
  CHECK(!blood_last_trap_code());
  CHECK(prepare(&constants, 0, 50, W, H, 0, true, 12) && constants.instances == 0);
  CHECK(prepare(&constants, 0, 50, W, H, 0, true, 3) && constants.instances > 0 && constants.instances < 50);
  Capture c = capture_open_options(W, H, timer);
  LitSlot slot = {c.device, 1, pass_open(c, WGPUTextureFormat_RGBA8Unorm, W, H)};
  CHECK(!lit_find(&slot, 1, c.device, 2));
  LitPass *pass = lit_find(&slot, 1, c.device, 1);
  CHECK(pass);
  if (morph) {
    CHECK(!timer && !stages && pass->targets==2);
    CHECK(pass->initial_bytes==sizeof pixels+(paint ? sizeof detail+sizeof rough_map+sizeof emission_map : 0)+4*(ni+6)+nv*(48+(directions ? 100 : 24)));
    CHECK(prepare(&constants,30,1,W,H,0,true,0));
    LitDraw draw;
    if (paint) {
      WGPULimits caps=WGPU_LIMITS_INIT;
      CHECK(wgpuDeviceGetLimits(c.device,&caps)==WGPUStatus_Success);
      fprintf(stderr,"lit paint sampled textures %u, bindings %u, storage %u\n",
          caps.maxSampledTexturesPerShaderStage,caps.maxBindingsPerBindGroup,caps.maxStorageBuffersPerShaderStage);
      caps.maxSampledTexturesPerShaderStage=4;
      CHECK(lit_surface_limits(&caps));
      gfx_MaterialFrame malformed=surface_packet;
      malformed.rows[0][7]=129;
      CHECK(!lit_upload_morph(pass,c.queue,&draw,&malformed,448,vertices,64,joints,48*nj,weights,2));
      malformed=surface_packet;
      malformed.sun_1[3]=NAN;
      CHECK(!lit_upload_morph(pass,c.queue,&draw,&malformed,448,vertices,64,joints,48*nj,weights,2));
      malformed=surface_packet;
      malformed.rows[1][11]=1;
      CHECK(!lit_upload_morph(pass,c.queue,&draw,&malformed,448,vertices,64,joints,48*nj,weights,2));
      CHECK(rig_fog(&surface_packet,1,&fog_packet,1,64)==592);
      fog_packet.scatter[3]=1.1f;
      CHECK(!lit_upload_morph(pass,c.queue,&draw,&fog_packet,592,vertices,64,joints,48*nj,weights,2));
      CHECK(!lit_upload_morph(pass,c.queue,&draw,&fog_packet,448,vertices,64,joints,48*nj,weights,2));
      CHECK(rig_lamps(&surface_packet,1,&lamp_packet,1,512)==640);
      CHECK(!lit_upload_morph(pass,c.queue,&draw,&lamp_packet,592,vertices,64,joints,48*nj,weights,2));
      lamp_packet.lights[0][11]=1;
      CHECK(!lit_upload_morph(pass,c.queue,&draw,&lamp_packet,640,vertices,64,joints,48*nj,weights,2));
      CHECK(!lit_resize(pass,c.device,0,H) && !lit_resize(pass,NULL,W,H));
    }
    CHECK(!lit_upload_morph(pass,c.queue,&draw,&constants,112,vertices,64,joints,48*nj,weights,1));
    pass->frame_limit=112+64+48*nj+7;
    CHECK(!lit_upload_morph(pass,c.queue,&draw,&constants,112,vertices,64,joints,48*nj,weights,2));
    pass->frame_limit=limits.frame;
    float bad[2]={NAN,0};
    CHECK(!lit_upload_morph(pass,c.queue,&draw,&constants,112,vertices,64,joints,48*nj,bad,2));
  }
  if (studio) {
    LitDraw invalid;
    gfx_Lighting bad = lights;
    bad.count = 65;
    CHECK(!lit_upload(pass, c.queue, &invalid, &bad, sizeof bad, vertices, 64,
                      joints, constants.instances*nj*48ull));
  }
  pass->frame_limit = 111;
  LitDraw rejected;
  CHECK(!lit_upload(pass, c.queue, &rejected, studio ? (void *)&lights : (void *)&constants,
      studio ? light_bytes : sizeof constants, vertices,
      16ull*((gpu ? 0 : constants.instances*nv)+4), joints, constants.instances*nj*48ull));
  pass->frame_limit = limits.frame;
  CHECK(!lit_readback_allowed(limits, W, H+1));
  const unsigned batches[] = {1,10,50};
  const unsigned ticks[] = {0,30,90,90};
  if (paint && !bench && !stream && !coverage) {
    for (unsigned sample=0;sample<9;sample++) for (unsigned side=0;side<2;side++) {
      finish_flags=(side^(sample&1))*64;
      uint64_t start=monotonic_ns();
      CHECK(prepare(&constants,90,1,W,H,0,true,0));
      WGPUCommandEncoder enc=wgpuDeviceCreateCommandEncoder(c.device,NULL);
      CHECK(encode(pass,c,enc,c.view,&constants));
      uint64_t done=finish(c,enc);
      if (sample) printf("air %u %u %.6f\n",sample,finish_flags,(done-start)/1e6);
    }
    const unsigned lamps[]={0,1,4,8,16};
    for (unsigned sample=0;sample<6;sample++) for (unsigned k=0;k<5;k++) {
      unsigned i=(k+sample)%5;
      finish_flags=(i+1)*256;
      uint64_t start=monotonic_ns();
      CHECK(prepare(&constants,90,1,W,H,0,true,0));
      CHECK(paint_bytes==592+48*lamps[i]);
      WGPUCommandEncoder enc=wgpuDeviceCreateCommandEncoder(c.device,NULL);
      CHECK(encode(pass,c,enc,c.view,&constants));
      uint64_t done=finish(c,enc);
      if (sample) printf("lamps %u %u %.6f\n",sample,lamps[i],(done-start)/1e6);
    }
    finish_flags=0;
  }
  if (timer) {
    CHECK(gpu);
    measure_passes(c, pass);
    lit_evict(&slot);
    capture_close(c);
    return 0;
  }
  unsigned samples = 0;
  if (stream) {
    WGPUAdapterInfo info = WGPU_ADAPTER_INFO_INIT;
    CHECK(wgpuAdapterGetInfo(c.adapter, &info) == WGPUStatus_Success);
    printf("Driver %.*s\n", (int)info.description.length, info.description.data ? info.description.data : "");
    wgpuAdapterInfoFreeMembers(info);
    CHECK(scanf("%4u", &samples) == 1 && samples > 0 && samples <= 256);
  }
  for (unsigned b=0; b<(stream ? 1 : 3); b++) {
    unsigned n = batches[b];
    if (stages) {
      profile(c, pass, n);
      continue;
    }
    for (unsigned step=0; step<(stream ? samples : bench ? 50 : coverage ? 3 : paint ? (n==1 ? 20 : 5) : 4); ++step) {
      unsigned tick = bench || stream ? step : ticks[step<4 ? step : 2]*(frames/120);
      unsigned shadows = bench || step!=3;
      if (paint && !bench && !stream) {
        const uint32_t presets[]={0,0,0,0,1,2,4,8,16,32,64,128,160,96,256,512,768,1024,1280,832};
        finish_flags=n!=1 && step==4 ? 64 : presets[step];
      }
      if (stream) {
        CHECK(scanf("%4u%4u%4u", &n, &tick, &shadows) == 3);
        CHECK((n == 1 || n == 10 || n == 50) && tick < frames && shadows <= 1);
      }
      uint64_t start = monotonic_ns();
      CHECK(prepare(&constants, tick, n, W, H, 0, shadows, 0));
      CHECK(constants.instances == n);
      uint64_t skin = monotonic_ns();
      WGPUCommandEncoder enc = wgpuDeviceCreateCommandEncoder(c.device, NULL);
      CHECK(encode(pass, c, enc, c.view, &constants));
      if (bench) {
        WGPUCommandBuffer cmd = wgpuCommandEncoderFinish(enc, NULL);
        wgpuQueueSubmit(c.queue, 1, &cmd);
        wgpuCommandBufferRelease(cmd);
        wgpuCommandEncoderRelease(enc);
        uint64_t submitted = monotonic_ns();
        wgpuDevicePoll(c.device, true, NULL);
        uint64_t done = monotonic_ns();
        if (step >= 10) printf("ns %u %llu %llu %llu\n", n, (unsigned long long)(skin-start),
            (unsigned long long)(submitted-skin), (unsigned long long)(done-start));
      } else {
        CHECK(lit_readback_allowed(limits, W, H));
        const unsigned char *pixels = capture_read(c, enc);
        if (morph && n==1 && !stream && !coverage) {
          static gfx_LitVertex actual[Rows];
          static float reference[Rows*10];
          CHECK(pass->frame_bytes==(paint ? paint_bytes : 112)+64+48*nj+8);
          CHECK(capture_buffer(c,pass->vertices,0,actual,16*nv,16*nv));
          CHECK(rig_reference(bytes,file_size,tick,reference,Rows*10)==nv);
          float peak=0;
          for (unsigned i=0;i<nv;i++) for (unsigned j=0;j<3;j++) {
            float delta=fabsf(actual[i].position[j]-reference[i*3+j]);
            CHECK(delta<0.00001f);
            if (delta>peak) peak=delta;
          }
          if (directions) {
            static float basis[Rows*8];
            uint64_t at,length;
            LitDraw draw={.instances=n};
            CHECK(!lit_frame_range(pass,draw,32*nv-1,&at,&length));
            CHECK(lit_frame_range(pass,draw,32*nv,&at,&length));
            CHECK(at+length==48ull*MaxInstances*nv+64 && length==32*nv);
            CHECK(capture_buffer(c,pass->vertices,at,basis,length,32*nv));
            float errors[2]={0,0};
            for (unsigned i=0;i<nv;i++) for (unsigned j=0;j<7;j++) {
              float a=basis[i*8+j+(j>=3)], b=reference[3*nv+7*i+j];
              float delta=fabsf(a-b);
              CHECK(j==6 ? a==b && fabsf(a)==1 : delta<0.00001f);
              if (delta>errors[j>=3]) errors[j>=3]=delta;
            }
            printf("normal %g tangent %g\n",errors[0],errors[1]);
          }
          char file[128];
          snprintf(file,sizeof file,"%s/reference-%u.bin",prefix,tick);
          FILE *f=fopen(file,"wb");
          CHECK(f && fwrite(reference,directions ? 40 : 12,nv,f)==nv && !fclose(f));
          printf("morph tick %u max error %g initial %zu frame %zu\n",tick,peak,pass->initial_bytes,pass->frame_bytes);
        }
        if (coverage) {
          uint64_t fragments = 0;
          unsigned covered = 0, peak = 0;
          for (size_t i=0; i<W*H; ++i) {
            unsigned v = pixels[i*4];
            fragments += v;
            covered += v != 0;
            if (v > peak) peak = v;
          }
          CHECK(covered && peak < 255);
          printf("coverage %u %u %u %llu %u\n", n, tick, covered, (unsigned long long)fragments, peak);
          wgpuBufferUnmap(c.readback);
          continue;
        }
        char path[128];
        if (stream) {
          printf("Frame %u %llu\n", step, (unsigned long long)(monotonic_ns()-start));
          snprintf(path, sizeof path, "%04u.rgba", step);
        } else snprintf(path, sizeof path, "%s/rig-%u-%u.rgba", prefix, n, step);
        FILE *image = fopen(path, "wb");
        CHECK(image && fwrite(pixels, 1, W*H*4, image) == W*H*4 && fclose(image) == 0);
        if (!stream && (paint || studio) && n==1 && (step==2 || step==10 || step==19)) {
          // Preserve the complete range list and translucent strip order.
          static unsigned char original[W*H*4];
          memcpy(original,pixels,sizeof original);
          wgpuBufferUnmap(c.readback);
          WGPUCommandEncoder again=wgpuDeviceCreateCommandEncoder(c.device,NULL);
          CHECK(lit_redraw(pass,c.queue,again,c.view,&constants.camera,64));
          CHECK(!memcmp(original,capture_read(c,again),sizeof original));
        }
        wgpuBufferUnmap(c.readback);
      }
    }
  }
  lit_evict(&slot);
  lit_evict(&slot);
  capture_close(c);
}
