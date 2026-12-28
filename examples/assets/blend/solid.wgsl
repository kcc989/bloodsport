@fragment fn fs(@builtin(position) p:vec4f)->@location(0) vec4f {
    let color=sample_card(p);
    if (color.a<card.options.y) { discard; }
    return vec4f(color.rgb,1.);
}
