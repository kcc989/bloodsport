struct Box { center:vec3f, paint:u32, size:vec3f, pad:u32 }
struct Point { @builtin(position) p:vec4f, @location(0) color:vec3f, @location(1) world:vec3f,
               @location(2) @interpolate(flat) paint:u32 }
@group(0) @binding(0) var<storage,read> boxes:array<Box>;
@group(0) @binding(1) var<uniform> view:vec4f;
@vertex fn vs(@builtin(vertex_index) i:u32,@builtin(instance_index) id:u32) -> Point {
    let box=boxes[id];
    let paint=array<vec3f,9>(vec3f(.026,.47,.55),vec3f(.16,.226,.31),vec3f(.96,.83,.64),
        vec3f(.89,.083,.045),vec3f(.018,.22,.185),vec3f(.3,.59,.24),
        vec3f(.024,.052,.095),vec3f(1,.63,.078),vec3f(.66,.35,.155))[box.paint];
    let face=i/6;
    let axis=face%3;
    let vert=array<u32,6>(0,1,2,2,1,3)[i%6];
    var corner=vec3f(0);
    corner[axis]=select(-.5,.5,face>=3);
    corner[(axis+1)%3]=select(-.5,.5,(vert&1)!=0);
    corner[(axis+2)%3]=select(-.5,.5,(vert&2)!=0);
    let world=box.center+corner*box.size;
    let right=dot(world.xz,vec2f(view.x,-view.y));
    let front=dot(world.xz,view.yx);
    let up=.8660254*world.y-.5*front;
    let depth=.5-(.5*world.y+.8660254*front)/32;
    let p=vec4f(right*27/320,(up-1.70)*27/192,depth,1);
    let tint=array<vec3f,3>(vec3f(.44,.52,.61),vec3f(1),vec3f(.88,.8,.75))[axis];
    return Point(p,paint*tint,world,box.paint);
}
@fragment fn fs(v:Point) -> @location(0) vec4f {
    var color=v.color;
    if v.paint==0u && v.world.y>-.01 {
        let wave=v.world.z*9+sin(v.world.x*1.65);
        let ripple=max(0,sin(wave)-.88)*max(0,cos(v.world.x*2+wave*.28));
        let shore=max(abs(v.world.x)-4,abs(v.world.z)-2.5);
        color+=vec3f(.45,.43,.29)*exp(-shore*3.)+ripple*2;
    }
    return vec4f(color,1);
}
