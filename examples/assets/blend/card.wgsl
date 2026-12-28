struct Card { rect:vec4f, tint:vec4f, options:vec4f, material:vec4f, maps:vec4f }
@group(0) @binding(0) var base:texture_2d<f32>;
@group(0) @binding(1) var<uniform> card:Card;

@vertex fn vs(@builtin(vertex_index) i:u32)->@builtin(position) vec4f {
    let uv=array<vec2f,6>(vec2f(0,0),vec2f(0,1),vec2f(1,1),
                          vec2f(0,0),vec2f(1,1),vec2f(1,0))[i];
    let pixel=card.rect.xy+uv*card.rect.zw;
    return vec4f(pixel*vec2f(1,-1)/128.+vec2f(-1,1),card.options.x,1.);
}

fn linear_rgb(c:vec3f)->vec3f {
    return select(pow((c+.055)/1.055,vec3f(2.4)),c/12.92,c<=vec3f(.04045));
}

// Repeat within each power-of-two tile, before adding its atlas origin.
// Color taps are returned in premultiplied linear light.
fn tap(pos:vec2i,origin:vec2i,size:i32,lod:i32,srgb:bool)->vec4f {
    let wrapped=pos & vec2i(size-1);
    let c=textureLoad(base,origin+wrapped,lod);
    if (srgb) { return vec4f(linear_rgb(c.rgb)*c.a,c.a); }
    return c;
}

fn bilinear(uv:vec2f,tile:vec2i,lod:i32,srgb:bool)->vec4f {
    let stride=1024>>u32(lod);
    let origin=tile*stride;
    let size=select(stride,stride/2,all(tile==vec2i(1)));
    let xy=uv*f32(size)-.5;
    let pos=vec2i(floor(xy));
    let w=fract(xy);
    let a=mix(tap(pos,origin,size,lod,srgb),tap(pos+vec2i(1,0),origin,size,lod,srgb),w.x);
    let b=mix(tap(pos+vec2i(0,1),origin,size,lod,srgb),tap(pos+vec2i(1),origin,size,lod,srgb),w.x);
    let c=mix(a,b,w.y);
    if (!srgb || c.a==0.) { return c; }
    return vec4f(c.rgb/c.a,c.a);
}

fn sample_card(p:vec4f)->vec4f {
    // Synthetic UV placement avoids nearest-filter ties.
    let uv=(p.xy-card.rect.xy-.0625)/card.rect.zw;
    let at=vec2i(uv*1024.);
    let lod=i32(card.maps.w);
    var sample=vec4f(0);
    if (lod==0) { sample=textureLoad(base,at,0); }
    let front=vec3f(0,0,1);
    var n=front;
    var color=sample*card.tint;
    if (card.material.x<0.) { return color; }
    var metal=card.options.w;
    var rough=card.material.x;
    var emission=card.material.yzw;
    var occlusion=1.;
    if (card.maps.x>0.) {
        // Single linear atlas. Decode only the two sRGB colors.
        var orm:vec3f;
        var normal:vec3f;
        var glow:vec3f;
        if (lod>0) {
            // First row and column straddle repeat boundaries.
            let st=(p.xy-card.rect.xy-.4375)/card.rect.zw;
            color=bilinear(st,vec2i(0),lod,true)*card.tint;
            orm=bilinear(st,vec2i(1,0),lod,false).rgb;
            normal=bilinear(st,vec2i(0,1),lod,false).rgb*2.-1.;
            glow=bilinear(st,vec2i(1),lod-1,true).rgb;
        } else {
            color=vec4f(linear_rgb(sample.rgb),sample.a)*card.tint;
            orm=textureLoad(base,at+vec2i(1024,0),0).rgb;
            normal=textureLoad(base,at+vec2i(0,1024),0).rgb*2.-1.;
            glow=linear_rgb(textureLoad(base,vec2i(uv*512.)+vec2i(1024),0).rgb);
        }
        metal*=orm.b;
        rough*=orm.g;
        occlusion=mix(1.,orm.r,card.maps.y);
        emission*=glow;
        // U increases right, V down, giving a negative tangent sign.
        n=normalize(vec3f(normal.xy*vec2f(1,-1)*card.maps.z,max(.001,normal.z)));
    }
    let rgb=paint_linear(color.rgb,n,vec3f(.48,.36,.8),front,metal,rough,0.,1.,
                         vec3f(2.,1.7,1.4),vec3f(.12,.15,.2),occlusion,emission);
    return vec4f(rgb,color.a);
}
