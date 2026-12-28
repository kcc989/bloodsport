// Pass timestamps are meaningful only when the adapter exposes TimestampQuery.
// Copy six ticks after the frame. Map outside the measured render passes.
static WGPUBuffer begin_ticks(Capture c, LitPass *pass, double *scale) {
  bool supported = wgpuDeviceHasFeature(c.device, WGPUFeatureName_TimestampQuery);
  WGPUBuffer resolve = NULL;
  double period = 0;
  if (supported) {
    WGPUQuerySetDescriptor d = WGPU_QUERY_SET_DESCRIPTOR_INIT;
    d.type = WGPUQueryType_Timestamp;
    d.count = 6;
    pass->timestamps = wgpuDeviceCreateQuerySet(c.device, &d);
    WGPUBufferDescriptor bd = WGPU_BUFFER_DESCRIPTOR_INIT;
    bd.usage = WGPUBufferUsage_QueryResolve | WGPUBufferUsage_CopySrc;
    bd.size = 48;
    resolve = wgpuDeviceCreateBuffer(c.device, &bd);
    period = wgpuQueueGetTimestampPeriod(c.queue);
    CHECK(resolve && pass->timestamps && isfinite(period) && period>0 && limits.readback>=48);
  }
  printf("timestamp_ns_per_tick %.9g\n", period);
  *scale=period;
  return resolve;
}

static void end_ticks(LitPass *pass,WGPUBuffer resolve) {
  if (resolve) wgpuBufferRelease(resolve);
  if (pass->timestamps) wgpuQuerySetRelease(pass->timestamps);
  pass->timestamps = NULL;
}

static void measure_passes(Capture c, LitPass *pass) {
  double period;
  WGPUBuffer resolve=begin_ticks(c,pass,&period);
  bool supported=resolve!=NULL;
  for (unsigned n=1; n<=50; n=(n==1 ? 10 : n*5)) {
    for (unsigned frame=0; frame<25; ++frame) {
      gfx_LitView view;
      unsigned tick = frame*3;
      uint64_t start = monotonic_ns();
      CHECK(prepare(&view, tick, n, W, H, 0, true, 0) && view.instances == n);
      WGPUCommandEncoder enc = wgpuDeviceCreateCommandEncoder(c.device, NULL);
      CHECK(encode(pass, c, enc, c.view, &view));
      if (supported) {
        wgpuCommandEncoderResolveQuerySet(enc, pass->timestamps, 0, 6, resolve, 0);
        wgpuCommandEncoderCopyBufferToBuffer(enc, resolve, 0, c.readback, 0, 48);
      }
      uint64_t elapsed = finish(c, enc)-start;
      if (frame<5) continue;
      printf("frame %u %.6f", n, elapsed/1e6);
      if (supported) {
        bool ok = false;
        wgpuBufferMapAsync(c.readback, WGPUMapMode_Read, 0, 48, (WGPUBufferMapCallbackInfo){
          .mode = WGPUCallbackMode_AllowSpontaneous, .callback = mapped, .userdata1 = &ok});
        wgpuDevicePoll(c.device, true, NULL);
        CHECK(ok);
        const uint64_t *ticks = wgpuBufferGetConstMappedRange(c.readback, 0, 48);
        CHECK(ticks);
        for (int i=0; i<6; i+=2) {
          if (ticks[i+1] > ticks[i]) printf(" %.6f", (ticks[i+1]-ticks[i])*period/1e6);
          else printf(" unavailable");
        }
        wgpuBufferUnmap(c.readback);
      }
      puts("");
    }
  }
  end_ticks(pass,resolve);
}
