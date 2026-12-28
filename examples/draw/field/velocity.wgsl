@fragment fn fs(@builtin(position) pos:vec4f) -> @location(0) vec4f {
    let on_tram=carriage(local(world(pos.xy+scene.sample_key.xy)));
    let camera_shift=scene.camera.y-scene.camera.z;
    let shift=select(0.,scene.camera.w-scene.sample_key.w,on_tram);
    let motion=vec2f(camera_shift-shift,.092*shift)/scene.camera.x;
    return vec4f(motion,select(8.,2.,on_tram),1);
}
