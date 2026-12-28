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
static bool linear=true;
static bool morph, directions, paint;
static gfx_MaterialFrame surface_packet;
static gfx_FogFrame fog_packet;
static gfx_LocalFrame lamp_packet;
static gfx_SpotFrame spot_packet;
static gfx_ReceiverFrame receiver_packet;
static gfx_FullFrame full_packet;
static unsigned paint_bytes;
static uint32_t finish_flags;
static unsigned char detail[64*64*4], rough_map[256*256*4], emission_map[256*256*4];
static float offsets[25*Rows], curves[240], weights[2*MaxInstances];
static unsigned char bytes[1<<20];
static size_t file_size;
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

static size_t read_asset(const char *path,unsigned char *data,size_t capacity) {
  FILE *file=fopen(path,"rb");
  CHECK(file);
  size_t size=fread(data,1,capacity,file);
  CHECK(size && fgetc(file)==EOF && !ferror(file) && !fclose(file));
  return size;
}

static void load_rig(void) {
  bool cooked=enabled("RIG_COOKED");
  studio = cooked || enabled("RIG_STUDIO");
  paint=enabled("RIG_PAINT");
  directions = paint || enabled("RIG_FRAMES");
  morph = directions || enabled("RIG_MORPH");
  knight = morph || studio || enabled("RIG_KNIGHT");
  shell = !knight && enabled("RIG_SHELL");
  bool preview = (shell || knight) && enabled("RIG_LOD");
  gpu = !enabled("RIG_CPU");
  CHECK(!studio || gpu);
  CHECK(!morph || (gpu && !studio && !preview));
  frames = shell ? 240 : 120;
  shadow_size = enabled("RIG_LOW") ? 512 : 1024;
  snprintf(prefix, sizeof prefix, "%s-%s-%u", paint ? "paint" : directions ? "frames" : morph ? "morph" : cooked ? "cooked" : studio ? "studio" : knight ? (preview ? "knight-low" : "knight") : preview ? "preview" : shell ? "shell" : "robot",
           gpu ? "gpu" : "cpu", shadow_size);

  uint32_t counts[4];
  if (cooked) {
    static unsigned char manifest[4096],material[4096],clip[1<<20],texture[64+sizeof pixels];
    size_t mn=read_asset("web/cooked/manifest.json",manifest,sizeof manifest);
    size_t bn=read_asset("web/cooked/mesh.bmas",bytes,sizeof bytes);
    size_t cn=read_asset("web/cooked/clip.bmas",clip,sizeof clip);
    size_t tn=read_asset("web/cooked/texture.bmas",texture,sizeof texture);
    size_t an=read_asset("web/cooked/material.json",material,sizeof material);
    unsigned offset=rig_cooked(manifest,mn,bytes,bn,clip,cn,texture,tn,material,an,
                              bind_rows,Rows,poses,Samples,indices,MaxIndices,counts,4);
    linear=counts[3]!=0;
    CHECK(offset && offset+sizeof pixels==tn);
    memcpy(pixels,texture+offset,sizeof pixels);
  } else {
    size_t size=read_asset(paint ? "web/paint.glb" : directions ? "web/frames.glb" : morph ? "web/morph.glb" : knight ? (preview ? "web/knight-low.glb" : "web/knight.glb") :
                           shell ? "web/shell.glb" : "web/robot.glb",bytes,sizeof bytes);
    if (knight) {
      CHECK(read_asset("web/knight.rgba",pixels,sizeof pixels)==sizeof pixels);
      if (paint) {
        CHECK(read_asset("web/detail.rgba",detail,sizeof detail)==sizeof detail);
        CHECK(read_asset("web/metal-rough.rgba",rough_map,sizeof rough_map)==sizeof rough_map);
        CHECK(read_asset("web/emissive.rgba",emission_map,sizeof emission_map)==sizeof emission_map);
      }
      file_size=size;
      if (morph) CHECK(rig_morph(bytes,size,50,bind_rows,Rows,poses,Samples,indices,MaxIndices,
                                 counts,3,offsets,directions ? 25*Rows : 6*Rows,curves,240));
      else CHECK((studio ? rig_smooth : rig_textured)(bytes,size,50,bind_rows,Rows,poses,Samples,
                                                indices,MaxIndices,counts,3,0.8f));
    } else CHECK(rig_load(bytes,size,shell ? 0 : 11,bind_rows,Rows,poses,Samples,
                           indices,MaxIndices,counts,3));
  }
  if (studio && enabled("RIG_BGRA")) {
    for (size_t i=0; i<sizeof pixels; i+=4) {
      unsigned char red = pixels[i];
      pixels[i] = pixels[i+2];
      pixels[i+2] = red;
    }
  }
  if (preview && shell) CHECK(rig_preview(bind_rows, Rows, indices, MaxIndices, counts, 3));
  nv = counts[0];
  ni = counts[1];
  nj = counts[2];
  CHECK(knight ? (nj == 41 && (preview || (nv == 3716 && ni == 12444))) : preview ? (nv == 1300 && ni == 7680 && nj == 17) : shell ? (nv == 10280 && ni == 61440 && nj == 17) : (nv == 224 && ni == 1008 && nj == 11));
}

static LitPass pass_open(Capture c, WGPUTextureFormat format, uint32_t w, uint32_t h) {
  unsigned white = UINT32_MAX;
  LitAtlas atlas = knight ? (LitAtlas){pixels,1024,1024,sizeof pixels} : (LitAtlas){&white,1,1,4};
  atlas.frames = directions;
  if (paint) {
    atlas.spot_shadow=true;
    atlas.full_lights=enabled("RIG_FULL");
    atlas.format=LitSRGB8;
    WGPULimits caps=WGPU_LIMITS_INIT;
    CHECK(wgpuDeviceGetLimits(c.device,&caps)==WGPUStatus_Success);
    const char *missing=atlas.full_lights ? lit_full_limits(&caps) : lit_surface_limits(&caps);
    if (missing) fprintf(stderr,"lit paint unavailable: %s\n",missing);
    CHECK(!missing);
    atlas.metallic_roughness=(LitMap){rough_map,256,256,sizeof rough_map};
    atlas.emissive=(LitMap){emission_map,256,256,sizeof emission_map};
    atlas.normal=detail;
    atlas.normal_width=atlas.normal_height=64;
    atlas.normal_bytes=sizeof detail;
    atlas.filter=LitLinear;
  }
  atlas.coverage = coverage;
  if (studio) {
    atlas.smooth = true;
    atlas.filter = linear ? LitLinear : LitNearest;
    if (enabled("RIG_BGRA")) {
      atlas.format = LitBGRA8;
      atlas.address = LitRepeat;
    }
    atlas.cull = enabled("RIG_CULL") ? LitBack : LitTwoSided;
    atlas.blend = enabled("RIG_ADD") ? LitAdd : LitOver;
    atlas.overlay = enabled("RIG_OVERLAY");
  }
  return lit_morph_open(c.device, c.queue, format, w, h, indices, ni, 6, nv, MaxInstances, 4,
                  shadow_size, bind_rows, 48ull*nv, gpu ? nj : 0, atlas, limits, offsets, directions ? nv*25 : morph ? nv*6 : 0);
}

static bool prepare(gfx_LitView *view, uint32_t tick, uint32_t n, uint32_t w, uint32_t h,
                    float orbit, bool shadows, float pan) {
  if (morph) {
    if (!rig_morph_batch(bind_rows,nv,poses,frames*nj,vertices,4,view,1,joints,
      MaxInstances*64,tick,n,w,h,orbit,shadows,gpu,pan,curves,240,weights,MaxInstances*2)) return false;
    if (paint) {
      paint_bytes=rig_finish(view,1,&surface_packet,1,finish_flags);
      if (paint_bytes!=448) return false;
      if (finish_flags&262144) {
        paint_bytes=rig_full(&surface_packet,1,&full_packet,1,finish_flags);
        if (!paint_bytes) return false;
      } else if ((finish_flags&131072) && n==1) {
        paint_bytes=rig_receivers(&surface_packet,1,&receiver_packet,1,finish_flags);
        if (paint_bytes!=sizeof receiver_packet) return false;
      } else if (finish_flags>=256) {
        paint_bytes=rig_lamps(&surface_packet,1,&lamp_packet,1,finish_flags);
        if (!paint_bytes) return false;
        if (finish_flags>=2048 && !(finish_flags&16384)) {
          paint_bytes=rig_spot(&lamp_packet,1,&spot_packet,1,finish_flags);
          if (paint_bytes!=sizeof spot_packet) return false;
        }
      } else if (finish_flags&192) {
        paint_bytes=rig_fog(&surface_packet,1,&fog_packet,1,finish_flags);
        if (paint_bytes!=sizeof fog_packet) return false;
      }
      return true;
    }
    if (directions) view->focus[3]=2;
    return true;
  }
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
  if (morph) {
    LitDraw draw;
    const void *packet=(finish_flags&262144) ? (void *)&full_packet :
        paint_bytes==sizeof receiver_packet ? (void *)&receiver_packet :
        paint_bytes==sizeof spot_packet ? (void *)&spot_packet : finish_flags>=256 ? (void *)&lamp_packet :
        paint_bytes==sizeof fog_packet ? (void *)&fog_packet : (void *)&surface_packet;
    return lit_upload_morph(pass,c.queue,&draw,paint ? packet : (const void *)view,paint ? paint_bytes : sizeof(*view),vertices,64,joints,
             view->instances*nj*48ull,weights,view->instances*2) &&
           lit_record(pass,enc,draw,output);
  }
  return lit_encode(pass, c.queue, enc, output, studio ? (void *)&lights : (void *)view,
      studio ? light_bytes : sizeof(*view), vertices,
      records*sizeof(*vertices), joints, view->instances*nj*sizeof(*joints));
}

// The plain example has one fixed floor, fixed light and deterministic
// pose order when every requested instance is visible. Other layouts and
// partial lists deliberately take the full path.
typedef struct {
  unsigned tick, count;
  gfx_LitView previous;
} RigHistory;

static inline bool rig_present(RigHistory *history, LitPass *pass, Capture c,
    WGPUCommandEncoder enc, WGPUTextureView output, const gfx_LitView *view,
    unsigned tick, unsigned count) {
  bool eligible = gpu && !studio && !morph && view->instances==count;
  bool ok;
  if (eligible && pass->can_redraw && history->count==count &&
      history->previous.shadows==view->shadows && history->tick==tick)
    ok=lit_redraw(pass,c.queue,enc,output,&view->camera,64);
  else if (eligible && pass->can_redraw && history->count==count &&
           !memcmp(&history->previous,view,sizeof *view))
    ok=lit_repose(pass,c.queue,enc,output,joints,48ull*nj*count);
  else
    ok=encode(pass,c,enc,output,view);
  history->count=ok && eligible ? count : 0;
  history->tick=tick;
  history->previous=*view;
  return ok;
}
