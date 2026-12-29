// Text from write_text in text.blood. Group 0 has the view and the glyphs.
// The font is original to this repository. Each glyph is five by eight dots:
// five bits for each row, the top four rows first. The last one is a box for
// characters that the font does not have.
struct TextGlyph { at:vec2f, size:f32, code:u32, color:vec4f }
struct TextPixel { @builtin(position) p:vec4f, @location(0) place:vec2f,
    @location(1) @interpolate(flat) code:u32, @location(2) @interpolate(flat) color:vec4f }
@group(0) @binding(0) var<uniform> view:vec4f;
@group(0) @binding(1) var<storage,read> glyphs:array<TextGlyph>;
const font=array<vec2u,95>(
    vec2u(0x21084,0x01004),vec2u(0x0014a,0x00000),vec2u(0x57d4a,0x0295f),vec2u(0x717c4,0x011f4),
    vec2u(0x22263,0x06322),vec2u(0x11526,0x05935),vec2u(0x00084,0x00000),vec2u(0x10888,0x02082),
    vec2u(0x42082,0x00888),vec2u(0x75480,0x00095),vec2u(0xf9080,0x00084),vec2u(0x00000,0x11080),
    vec2u(0xf8000,0x00000),vec2u(0x00000,0x01000),vec2u(0x22200,0x00022),vec2u(0xae62e,0x03a33),
    vec2u(0x210c4,0x03884),vec2u(0x4422e,0x07c44),vec2u(0x4111f,0x03a30),vec2u(0x4a988,0x0211f),
    vec2u(0x83c3f,0x03a30),vec2u(0x7844c,0x03a31),vec2u(0x2221f,0x00842),vec2u(0x7462e,0x03a31),
    vec2u(0xf462e,0x01910),vec2u(0x00080,0x00080),vec2u(0x00080,0x11080),vec2u(0x08888,0x02082),
    vec2u(0x07c00,0x0001f),vec2u(0x82082,0x00888),vec2u(0x4422e,0x01004),vec2u(0xaf62e,0x0383d),
    vec2u(0xfc62e,0x04631),vec2u(0x7c62f,0x03e31),vec2u(0x0862e,0x03a21),vec2u(0x8c62f,0x03e31),
    vec2u(0x7843f,0x07c21),vec2u(0x7843f,0x00421),vec2u(0xe862e,0x03a31),vec2u(0xfc631,0x04631),
    vec2u(0x2108e,0x03884),vec2u(0x4211c,0x01928),vec2u(0x19531,0x04525),vec2u(0x08421,0x07c21),
    vec2u(0xad771,0x04631),vec2u(0xcd671,0x04631),vec2u(0x8c62e,0x03a31),vec2u(0x7c62f,0x00421),
    vec2u(0x8c62e,0x05935),vec2u(0x7c62f,0x04525),vec2u(0x7043e,0x03e10),vec2u(0x2109f,0x01084),
    vec2u(0x8c631,0x03a31),vec2u(0x8c631,0x01151),vec2u(0xac631,0x04775),vec2u(0x22a31,0x0462a),
    vec2u(0x22a31,0x01084),vec2u(0x2221f,0x07c22),vec2u(0x1084e,0x03842),vec2u(0x20820,0x00208),
    vec2u(0x4210e,0x03908),vec2u(0x04544,0x00000),vec2u(0x00000,0x07c00),vec2u(0x00082,0x00000),
    vec2u(0x83800,0x07a3e),vec2u(0x8bc21,0x03e31),vec2u(0x0b800,0x03a21),vec2u(0x8fa10,0x07a31),
    vec2u(0x8b800,0x0383f),vec2u(0x11c4c,0x00842),vec2u(0x8f800,0x743d1),vec2u(0x8bc21,0x04631),
    vec2u(0x21804,0x03884),vec2u(0x43008,0x32508),vec2u(0x2a421,0x024a3),vec2u(0x21086,0x03884),
    vec2u(0xaac00,0x046b5),vec2u(0x8bc00,0x04631),vec2u(0x8b800,0x03a31),vec2u(0x8bc00,0x085f1),
    vec2u(0x8f800,0x843d1),vec2u(0x9b400,0x00421),vec2u(0x0f800,0x03e0e),vec2u(0x11c42,0x03042),
    vec2u(0x8c400,0x05b31),vec2u(0x8c400,0x01151),vec2u(0x8c400,0x02ab5),vec2u(0x54400,0x04544),
    vec2u(0x8c400,0x743d1),vec2u(0x47c00,0x07c44),vec2u(0x11098,0x06084),vec2u(0x21084,0x01084),
    vec2u(0x41083,0x00c84),vec2u(0xa8800,0x00008),vec2u(0x8c63f,0x07e31));

// One dot of margin leaves room for the soft edge of the outer dots.
@vertex fn vs(@builtin(vertex_index) i:u32, @builtin(instance_index) k:u32) -> TextPixel {
    let g=glyphs[k];
    let corner=array<vec2f,6>(vec2f(0,0),vec2f(1,0),vec2f(0,1),vec2f(0,1),vec2f(1,0),vec2f(1,1))[i];
    let place=corner*vec2f(7,10)-1;
    let at=g.at+place*g.size/8;
    return TextPixel(vec4f(at.x/view.x*2-1,1-at.y/view.y*2,0,1),place,g.code,g.color);
}

// Premultiplied output. The pixel's coverage of each dot smooths every size.
@fragment fn fs(v:TextPixel) -> @location(0) vec4f {
    let reach=.5*fwidth(v.place);
    let rows=font[min(v.code,94u)];
    let first=vec2i(floor(v.place-reach));
    var ink=0.0;
    for (var y=0;y<3;y++) {
        for (var x=0;x<3;x++) {
            let at=first+vec2i(x,y);
            if (any(at<vec2i(0)) || any(at>=vec2i(5,8))) { continue; }
            let bits=select(rows.x,rows.y,at.y>3);
            if (((bits>>u32(5*(at.y&3)+at.x))&1u)==0u) { continue; }
            let low=max(v.place-reach,vec2f(at));
            let high=min(v.place+reach,vec2f(at+1));
            let part=max(high-low,vec2f(0))/max(2*reach,vec2f(1e-6));
            ink+=part.x*part.y;
        }
    }
    return vec4f(v.color.rgb*v.color.a,v.color.a)*min(ink,1);
}
