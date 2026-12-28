@fragment fn fs(@builtin(position) pos:vec4f) -> @location(0) vec4f {
    let p=pos.xy*scale.x;
    let r=length(p-vec2f(322,175));
    var c=mix(vec3f(.01,.023,.08),vec3f(.17,.065,.18),p.y/384);
    if r<162 { c=mix(vec3f(1,.5,.18),vec3f(.7,.04,.11),p.y/330); }
    if abs(r-172)<.65 || abs(r-184)<.5 { c=vec3f(.7,.34,.17); }
    if p.y>328 {
        c=vec3f(.013,.009,.042)+vec3f(.09,.025,.06)*exp(-(p.y-328)*.033);
        if abs(p.y-340)<1 || abs(p.y-361)<.5 { c=vec3f(.45,.095,.1); }
    }
    return vec4f(c,8);
}
