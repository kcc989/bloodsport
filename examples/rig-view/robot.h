#pragma once
#include "rig.h"
#include "capture.h"
#include "lit.h"

enum { W=960, H=540, Rows=2048, Samples=120*64, MaxIndices=16384, MaxInstances=50 };
static rig_view_Bind bind_rows[Rows];
static rig_view_Pose poses[Samples];
static gfx_LitVertex vertices[Rows*MaxInstances+4];
static uint32_t indices[MaxIndices];

static uint32_t nv, ni, nj;

static void load_robot(void) {
  FILE *f = fopen("web/robot.glb", "rb");
  CHECK(f);
  static unsigned char bytes[1<<20];
  size_t size = fread(bytes, 1, sizeof bytes, f);
  CHECK(feof(f) && !ferror(f) && fclose(f) == 0);
  uint32_t counts[3];
  CHECK(rig_load(bytes, size, 11, bind_rows, Rows, poses, Samples,
                 indices, MaxIndices, counts, 3));
  nv = counts[0];
  ni = counts[1];
  nj = counts[2];
  CHECK(nv == 224 && ni == 1008 && nj == 11);
}
