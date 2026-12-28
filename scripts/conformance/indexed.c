// Recreate the entire native device and verify a retained CPU packet twice.
#define _POSIX_C_SOURCE 200809L
#include "trace.h"
#include "capture.h"
#include "list.h"

static void render(const FRAME *f, unsigned char *image) {
    Capture c = capture_open(640, 400);
    DrawList list = {0};
    DrawTarget target = {0};
    DrawMesh mesh = {0};
    DrawMaterial paint[3] = {0};
    CHECK(dl_open(&list, c.device, c.queue, WGPUTextureFormat_RGBA8Unorm, 3));
    CHECK(dl_resize(&list, &target, 640, 400));
    CHECK(dl_mesh(&list, &mesh, f->xyz, 18, f->indices, 24));
    for (int i=0; i<3; ++i) CHECK(dl_material(&list, &paint[i], f->colors[i]));
    WGPUCommandEncoder enc = wgpuDeviceCreateCommandEncoder(c.device, NULL);
    CHECK(dl_encode(&list, enc, &target, c.view, &f->pass, f->draws, 3, &mesh, 1, paint, 3));
    const unsigned char *pixels = capture_read(c, enc);
    CHECK(pixels);
    memcpy(image, pixels, 640*400*4);
    wgpuBufferUnmap(c.readback);
    for (int i=0; i<3; ++i) dl_material_close(&paint[i]);
    dl_mesh_close(&mesh);
    dl_target_close(&target);
    dl_close(&list);
    capture_close(c);
}

int main(void) {
    _Static_assert(sizeof(FRAME) == 504 && offsetof(FRAME, draws) == 96 &&
        offsetof(FRAME, colors) == 288 && offsetof(FRAME, xyz) == 336 &&
        offsetof(FRAME, indices) == 408, "indexed frame layout");
    FRAME f;
    CHECK(fread(&f, sizeof f, 1, stdin) == 1);
    static unsigned char first[640*400*4], second[640*400*4];
    render(&f, first);
    render(&f, second);
    CHECK(!memcmp(first, second, sizeof first));
    FILE *file = fopen("native.rgba", "wb");
    CHECK(file && fwrite(second, sizeof second, 1, file) == 1);
    CHECK(fclose(file) == 0);
}
