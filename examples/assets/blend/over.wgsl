@group(0) @binding(2) var solidDepth:texture_depth_2d;
@fragment fn fs(@builtin(position) p:vec4f)->@location(0) vec4f {
    // The previous depth attachment is read-only in this color-only pass.
    if (p.z>=textureLoad(solidDepth,vec2i(p.xy),0)) { discard; }
    let color=sample_card(p);
    if (card.options.z==1.) { return vec4f(color.rgb*color.a,color.a); }
    return color;
}
