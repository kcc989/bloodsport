// Exercise the exact export ABI outside the browser, including refusal paths.
#include "mesh.h"
#include <assert.h>
#include <math.h>
#include <stdio.h>

int main(void) {
  uint8_t glb[4096], pixels[4096];
  gfx_Vertex vertices[24];
  uint32_t indices[36];
  gfx_Indexed info;
  gfx_Material material;
  gfx_Camera camera;
  FILE *file = fopen("web/cube.glb", "rb");
  assert(file);
  size_t n = fread(glb, 1, sizeof glb, file);
  assert(feof(file) && n > 12);
  fclose(file);
  assert(!mesh_decode(glb, n-1, vertices, 24, indices, 36, &info, 1));
  assert(!blood_last_trap_code());
  assert(!mesh_decode(glb, n, vertices, 23, indices, 36, &info, 1));
  assert(!blood_last_trap_code());
  assert(!mesh_decode(glb, n, vertices, 24, indices, 35, &info, 1));
  assert(!blood_last_trap_code());
  assert(mesh_decode(glb, n, vertices, 24, indices, 36, &info, 1));
  assert(info.vertices == 24 && info.indices == 36);
  assert(vertices[0].normal[2] == 1 && vertices[0].uv[1] == 0 && indices[35] == 23);
  assert(!mesh_material(&material, 1, pixels, 4095));
  assert(!blood_last_trap_code());
  assert(mesh_material(&material, 1, pixels, sizeof pixels));
  assert(material.width == 32 && material.height == 32 && pixels[3] == 255);
  assert(!mesh_camera(&camera, 1, 0, 540, 400, 270));
  assert(!blood_last_trap_code());
  assert(!mesh_camera(&camera, 1, 800, 540, NAN, 270));
  assert(!blood_last_trap_code());
  assert(mesh_camera(&camera, 1, 800, 540, 400, 270));
  assert(camera.eye[2] == 5 && camera.forward[2] == -1);
  assert(mesh_camera(&camera, 1, 800, 540, 50, 140));
  assert(camera.eye[0] < 0 && camera.eye[1] > 0);
  puts("Native GLB, material and camera exports verified");
}
