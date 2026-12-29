# Draw with your own shaders

`gfx` describes GPU work as a list of commands. Your Blood code writes the list. A
host runs it: [commands.js](../../backends/gfx-web/commands.js) in the browser or
[gfx_native.Commands](../../backends/gfx-native/commands.blood) in a native program.
Both use the same commands and the same WGSL files.

[Volley](../../examples/volley) is a complete game that works this way.

## The rules

- A **handle** names a resource. It is a slot from 1 to 63. After you dispose a
  resource, the next one in its slot must use the handle plus 64.
- Each **shader index** is the place of a WGSL text in the list that you give to the host.
- A render shader has the entry points `vs` and `fs`. A compute shader has `cs`.
- All resources of a shader are in `@group(0)`, at the bindings 0 to 3.
- The **payload** is one block of bytes with all data of the batch. Uploads copy from it.
- The order is: make, upload and dispose first, then draw. The last command is `finish`
  or `finish_at`.
- The host checks the complete list first. If one command is wrong, it does nothing and
  returns false.

## A first picture

This shader fills the window with moving color. Save it as `wave.wgsl`:

```wgsl
struct View { size:vec2f, time:f32, unused:f32 }
@group(0) @binding(0) var<uniform> view:View;

@vertex fn vs(@builtin(vertex_index) i:u32) -> @builtin(position) vec4f {
    // One triangle that covers the window.
    return vec4f(array<vec2f,3>(vec2f(-1,-1),vec2f(3,-1),vec2f(-1,3))[i],0,1);
}
@fragment fn fs(@builtin(position) p:vec4f) -> @location(0) vec4f {
    let at=p.xy/view.size;
    return vec4f(at,.5+.5*sin(view.time+6*at.x),1);
}
```

This function writes the commands for one picture. The first picture also makes the
resources. [guide_tests.blood](guide_tests.blood) tests it.

```blood
namespace wave

pub const OPS: u64 = 8
pub const WORDS: u64 = 4

pub fn plan(is_first: bool, time: f32, width: u32, height: u32, mut ops: [gfx.Command], mut data: [u32]) -> u32 {
    if ops.len() < OPS || data.len() < WORDS || width == 0 || height == 0 { return 0 }
    let n = 0u64
    if is_first {
        ops[0] = gfx.buffer(1, gfx.BufferDesc { bytes: 16, uniform: true })
        ops[1] = gfx.pass_pipeline(2, gfx.PassPipeline { shader: 0 })
        ops[2] = gfx.typed_group(3, gfx.BindDesc { pipeline: 2, resources: [1, 0, 0, 0] }, [.Uniform, .Empty, .Empty, .Empty])
        n = 3
    }
    data[0] = width.to_f32().to_bits()
    data[1] = height.to_f32().to_bits()
    data[2] = time.to_bits()
    ops[n] = gfx.upload(1, 0, 0, 16)
    ops[n + 1] = gfx.render(gfx.Render { group: 3, vertices: 3 })
    ops[n + 2] = gfx.finish_at(width, height)
    (n + 3).to_u32()
}
```

## Show it in a native window

Add the packages `gfx`, `gfx_native`, `gfx_window`, `platform`, `platform_native`, `bgpu`
and `bgpu_types`. [Volley's package file](../../examples/volley/native/package.blood) shows the
capabilities, and [its build script](../../examples/volley/build.sh) shows the build.

```blood
priv fn draw(window: platform_native.Handle, mut screen: gfx_window.Screen, shaders: [str]) needs { bgpu.Gpu, platform_native.Host, std.Log, std.sys.Clock } {
    let table = gfx_native.Commands.new(screen.format(), 1, 1)
    let ops = [gfx.Command {}; 8]
    let data = [0u32; 4]
    let is_first = true
    let start = std.perf.now_ns()
    let is_open = true
    while is_open {
        while platform_native.poll(window) is .Some(e) { if e.kind is .Close { is_open = false } }
        // No size means that the window is hidden.
        let .Some(size) = gfx_window.visible_size(window) else {
            std.time.sleep(std.time.millis(10))
            continue
        }
        let (width, height) = (size.pixel_width.to_u32(), size.pixel_height.to_u32())
        match move try { screen.next(width, height)? } {
            .Ok(frame) => {
                table.width = width
                table.height = height
                let time = (std.perf.now_ns() - start).to_f32() / 1000000000.0
                let count = plan(is_first, time, width, height, mut ops, mut data)
                let is_drawn = table.issue(screen.gpu.device, ops[0..count.to_u64()], bgpu.bytes_of(data), shaders, .Some(screen.view(frame)))
                screen.show(move frame)
                if !is_drawn { break }
                is_first = false
            }
            .Err(.Timeout | .Occluded | .Outdated) => std.time.sleep(std.time.millis(4))
            .Err(_) => break
        }
    }
    table.close(screen.gpu.device)
}
```

`Screen.show` frees the frame and its view. Do not drop them. `Screen.close` closes the
screen, and it must come before the window closes.

## Show it in the browser

Export two functions from a package for the browser. Its package file names them:
`ffi: Ffi { symbols: ["wave_plan", "wave_validate"] }`.

```blood
@export("wave_plan")
pub fn wave_plan(is_first: u32, time: f32, width: u32, height: u32, mut ops: [gfx.Command], mut data: [u32]) -> u32 {
    wave.plan(is_first != 0, time, width, height, mut ops, mut data)
}
@export("wave_validate")
pub fn wave_validate(mut table: [gfx.Command], ops: [gfx.Command], bytes: u32, shaders: u32) -> bool {
    gfx.validate_commands(mut table, ops, bytes, shaders)
}
```

Then run the commands. A slice is a pointer and a length in JavaScript:

```js
import {commandDevice} from "./commands.js";

const ops = app.blood_alloc(8*32, 16) >>> 0, data = app.blood_alloc(16, 16) >>> 0;
const graphics = commandDevice(device, format, app, app.wave_validate, [await read("wave.wgsl")]);
device.addEventListener("uncapturederror", e => console.error(e.error.message));
let first = 1;
function frame(now) {
  const {width, height} = canvas;
  const count = app.wave_plan(first, now/1000, width, height, ops, 8, data, 4);
  const view = context.getCurrentTexture().createView();
  if (!graphics.submit(ops, count, data, 16, view, width, height)) throw Error("The commands were refused.");
  first = 0;
  requestAnimationFrame(frame);
}
```

## Add a glow

[bloom.blood](bloom.blood) lets bright colors glow. Draw your scene to an HDR texture
in place of the window, with colors above 1 where it must glow.

1. Make the texture with `hdr_texture`. Set `offscreen` and `hdr` in the pipelines that draw to it.
2. Append `bloom_setup` one time. A `Bloom` uses 17 handles from `first`.
3. In each picture, upload `bloom_grade`. Draw the scene between `begin_pass` and `end_pass`.
   Then append `bloom_filter` and `bloom_present`.

The SDK joins the four shaders for you. In Blood, read the files of `BLOOM_FILES` and
call `bloom_shaders`. In the browser, call `await bloomShaders(read)` from commands.js.

For a new window size, append these in one batch. They keep the pipelines, so no shader
compiles again:

```blood
let n = gfx.bloom_unsize(mut ops, bloom).to_u64()
ops[n] = gfx.dispose(bloom.source)
bloom.source += 64
bloom.width = width
bloom.height = height
ops[n + 1] = gfx.hdr_texture(bloom.source, width, height)
n += 2 + gfx.bloom_resize(mut ops[n + 2..], mut bloom, budget).to_u64()
```

## Add text

[text.blood](text.blood) and `text.wgsl` draw text in a window without a font file. The
font has 5 by 7 dots and the ASCII characters.

1. Make a uniform buffer of 16 bytes and a storage buffer of 32 bytes for each character.
2. Make a pipeline with `alpha` and `premultiplied`, and a group with the two buffers.
3. Upload `text_view` and the words from `write_text`. Draw 6 vertices with one instance
   for each glyph.
4. To draw over a picture, open a pass with `ColorAttachment { load: true }`.

`View.plan` in [Volley](../../examples/volley/view.blood) does all of this.

## When nothing shows

- **The host returns false.** A handle is wrong, a resource is missing, or a pipeline does
  not fit its pass. A pipeline for a texture needs `offscreen`, and also `hdr` for an
  HDR texture. Test your plan with `validate_commands`, as in [guide_tests.blood](guide_tests.blood).
- **The page stops with a WGSL error.** The browser's check is stricter than the native one.
  For example, only the browser refuses `a>>b&1`. Test each shader in a browser too.
- **The picture is dark.** Shaders write to the window as they are. For linear colors,
  put `shadow.wgsl` before your shader and call `gfx_to_srgb`.
