//! A plan pins geometry identity only. Every check samples current collider poses.
use super::{colliders::token, geometry, prepared::filter, with, World};
use rapier3d::{parry::query::intersection_test, prelude::*};

#[no_mangle]
pub extern "C" fn bsp_plan_shape(w: u32, key: u32, t: u64, r: u32) -> u64 {
    with(w, |s| Some(geometry::replacement(s, key, t, r)?.2))
}

#[derive(Clone, Copy)]
struct Plan(u32, u64, u32, u64);

fn probe(s: &mut World, plan: Plan, f: &QueryFilter, siblings: bool, collect: bool) -> Option<u32> {
    let Plan(key, t, r, expected) = plan;
    let (h, shape, version) = geometry::replacement(s, key, t, r)?;
    if expected != version {
        return None;
    }
    let shape = shape.clone();
    let pose = s.shapes[h].position();
    if s.dirty {
        s.query.update(&s.shapes);
        s.dirty = false;
    }
    let bounds = shape.compute_aabb(pose);
    if !bounds
        .mins
        .iter()
        .chain(bounds.maxs.iter())
        .all(|v| v.is_finite())
    {
        return None;
    }
    let mut blocked = false;
    let mut invalid = false;
    s.query
        .colliders_with_aabb_intersecting_aabb(&bounds, |&other| {
            let co = &s.shapes[other];
            let owner = co.user_data as u32;
            if other == h || (!siblings && owner == key) || !f.test(&s.bodies, other, co) {
                return true;
            }
            match intersection_test(pose, &*shape, co.position(), co.shape()) {
                Ok(false) => true,
                Ok(true) => {
                    blocked = true;
                    if collect {
                        s.blockers.push((owner, token(other)));
                    }
                    collect
                }
                Err(_) => {
                    invalid = true;
                    false
                }
            }
        });
    if invalid {
        return None;
    }
    if collect {
        s.blockers.sort_unstable();
        return u32::try_from(s.blockers.len()).ok()?.checked_add(1);
    }
    Some(if blocked { 2 } else { 1 })
}

// 0 invalid, 1 clear, 2 blocked. Collection mode returns count + 1.
#[no_mangle]
pub extern "C" fn bsp_shape_probe(
    w: u32,
    key: u32,
    t: u64,
    r: u32,
    version: u64,
    mask: u32,
    membership: u32,
    flags: u32,
    exclude: u32,
    mode: u32,
) -> u32 {
    with(w, |s| {
        s.blockers.clear();
        if mode > 2 {
            return None;
        }
        let f = filter(s, mask, membership, flags & 1, exclude)?;
        let status = probe(s, Plan(key, t, r, version), &f, flags & 2 != 0, mode == 1)?;
        if mode == 2 && status == 1 {
            return geometry::replace(s, key, t, r);
        }
        Some(status)
    })
}

#[no_mangle]
pub extern "C" fn bsp_shape_blocker(w: u32, i: u32, field: u32) -> u64 {
    with(w, |s| {
        let &(owner, t) = s.blockers.get(i as usize)?;
        Some(if field == 0 { u64::from(owner) } else { t })
    })
}

#[no_mangle]
pub extern "C" fn bsp_shape_probe4(
    w: u32,
    mask: u32,
    membership: u32,
    flags: u32,
    exclude: u32,
    a: u32,
    at: u64,
    ar: u32,
    av: u64,
    b: u32,
    bt: u64,
    br: u32,
    bv: u64,
    c: u32,
    ct: u64,
    cr: u32,
    cv: u64,
    d: u32,
    dt: u64,
    dr: u32,
    dv: u64,
) -> u32 {
    with(w, |s| {
        let f = filter(s, mask, membership, flags & 1, exclude)?;
        let mut result = 0;
        for (i, p) in [
            Plan(a, at, ar, av),
            Plan(b, bt, br, bv),
            Plan(c, ct, cr, cv),
            Plan(d, dt, dr, dv),
        ]
        .into_iter()
        .enumerate()
        {
            if p.0 != 0 {
                result |= probe(s, p, &f, flags & 2 != 0, false).unwrap_or(0) << (2 * i);
            }
        }
        Some(result)
    })
}
