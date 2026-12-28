struct Card { rect:vec4f, tint:vec4f, options:vec4f }
@group(0) @binding(0) var base:texture_2d<f32>;
@group(0) @binding(1) var<uniform> card:Card;

@vertex fn vs(@builtin(vertex_index) i:u32)->@builtin(position) vec4f {
    let uv=array<vec2f,6>(vec2f(0,0),vec2f(0,1),vec2f(1,1),
                          vec2f(0,0),vec2f(1,1),vec2f(1,0))[i];
    let pixel=card.rect.xy+uv*card.rect.zw;
    return vec4f(pixel*vec2f(1,-1)/128.+vec2f(-1,1),card.options.x,1.);
}

fn sample_card(p:vec4f)->vec4f {
    // Synthetic UV placement avoids nearest-filter ties.
    let uv=(p.xy-card.rect.xy-.0625)/card.rect.zw;
    return textureLoad(base,vec2i(uv*vec2f(textureDimensions(base))),0)*card.tint;
}
