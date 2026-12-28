#pragma once
#include "rig.h"
#include "capture.h"
#include "lit.h"

enum { W=960, H=540, Rows=10280, Samples=240*64, MaxIndices=65536, MaxInstances=50 };
static rig_view_Bind bind_rows[Rows];
static rig_view_Pose poses[Samples];
static gfx_LitVertex vertices[Rows*MaxInstances+4];
static uint32_t indices[MaxIndices];

static gfx_Joint joints[MaxInstances*64];
static uint32_t nv, ni, nj, frames, shadow_size;
static bool gpu, shell, knight, studio, coverage;
static gfx_Lighting lights;
static unsigned light_flags = 7;
static size_t light_bytes;
static const LitBudget limits = {6<<20, 9<<20, W*H*4};
static unsigned char pixels[1024*1024*4];
static char prefix[64];

static bool enabled(const char *key) {
  const char *value = getenv(key);
  return value && !strcmp(value, "1");
}

static void load_rig(void) {
  studio = enabled("RIG_STUDIO");
  knight = studio || enabled("RIG_KNIGHT");
  shell = !knight && enabled("RIG_SHELL");
  bool preview = (shell || knight) && enabled("RIG_LOD");
  gpu = !enabled("RIG_CPU");
  CHECK(!studio || gpu);
  frames = shell ? 240 : 120;
  shadow_size = enabled("RIG_LOW") ? 512 : 1024;
  snprintf(prefix, sizeof prefix, "%s-%s-%u", studio ? "studio" : knight ? (preview ? "knight-low" : "knight") : preview ? "preview" : shell ? "shell" : "robot",
           gpu ? "gpu" : "cpu", shadow_size);
  FILE *f = fopen(knight ? (preview ? "web/knight-low.glb" : "web/knight.glb") : shell ? "web/shell.glb" : "web/robot.glb", "rb");
  CHECK(f);
  static unsigned char bytes[1<<20];
  size_t size = fread(bytes, 1, sizeof bytes, f);
  CHECK(feof(f) && !ferror(f) && fclose(f) == 0);
  uint32_t counts[3];
  if (knight) {
    f = fopen("web/knight.rgba", "rb");
    CHECK(f && fread(pixels, 1, sizeof pixels, f) == sizeof pixels && fclose(f) == 0);
    if (studio && enabled("RIG_BGRA")) {
      for (size_t i=0; i<sizeof pixels; i+=4) {
        unsigned char red = pixels[i];
        pixels[i] = pixels[i+2];
        pixels[i+2] = red;
      }
    }
    CHECK((studio ? rig_smooth : rig_textured)(bytes, size, 50, bind_rows, Rows, poses, Samples,
                       indices, MaxIndices, counts, 3, 0.8f));
  } else CHECK(rig_load(bytes, size, shell ? 0 : 11, bind_rows, Rows, poses, Samples,
                 indices, MaxIndices, counts, 3));
  if (preview && shell) CHECK(rig_preview(bind_rows, Rows, indices, MaxIndices, counts, 3));
  nv = counts[0];
  ni = counts[1];
  nj = counts[2];
  CHECK(knight ? (nj == 41 && (preview || (nv == 3716 && ni == 12444))) : preview ? (nv == 1300 && ni == 7680 && nj == 17) : shell ? (nv == 10280 && ni == 61440 && nj == 17) : (nv == 224 && ni == 1008 && nj == 11));
}

static LitPass pass_open(Capture c, WGPUTextureFormat format, uint32_t w, uint32_t h) {
  unsigned white = UINT32_MAX;
  LitAtlas atlas = knight ? (LitAtlas){pixels,1024,1024,sizeof pixels} : (LitAtlas){&white,1,1,4};
  atlas.coverage = coverage;
  if (studio) {
    atlas.smooth = true;
    atlas.filter = LitLinear;
    if (enabled("RIG_BGRA")) {
      atlas.format = LitBGRA8;
      atlas.address = LitRepeat;
    }
    atlas.cull = enabled("RIG_CULL") ? LitBack : LitTwoSided;
    atlas.blend = enabled("RIG_ADD") ? LitAdd : LitOver;
    atlas.overlay = enabled("RIG_OVERLAY");
  }
  return lit_material_open(c.device, c.queue, format, w, h, indices, ni, 6, nv, MaxInstances, 4,
                  shadow_size, bind_rows, 48ull*nv, gpu ? nj : 0, atlas, limits);
}

static bool prepare(gfx_LitView *view, uint32_t tick, uint32_t n, uint32_t w, uint32_t h,
                    float orbit, bool shadows, float pan) {
  if (!rig_batch(bind_rows, nv, poses, frames*nj, vertices, (gpu ? 0 : n*nv)+4,
      view, 1, joints, MaxInstances*64, tick, n, w, h, orbit, shadows, gpu, pan)) return false;
  if (studio) {
    light_bytes = rig_lights(view, 1, &lights, 1, tick, light_flags);
    if (!light_bytes) return false;
  }
  return true;
}

static bool encode(LitPass *pass, Capture c, WGPUCommandEncoder enc, WGPUTextureView output,
                   const gfx_LitView *view) {
  size_t records = gpu ? 4 : view->instances*nv+4;
  return lit_encode(pass, c.queue, enc, output, studio ? (void *)&lights : (void *)view,
      studio ? light_bytes : sizeof(*view), vertices,
      records*sizeof(*vertices), joints, view->instances*nj*sizeof(*joints));
}
