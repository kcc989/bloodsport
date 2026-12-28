//! Collect immutable snapshots. No application code runs during traversal.
use super::{bounded, colliders::token, prepared::filter, with};
use rapier3d::prelude::*;

pub(super) struct Sample {
    owner: u32,
    token: u64,
    pose: Isometry<Real>,
    bounds: Aabb,
}

#[no_mangle]
pub extern "C" fn bsp_frame(w: u32) -> u64 {
    with(w, |s| Some(s.frame))
}

#[no_mangle]
pub extern "C" fn bsp_spatial(
    w: u32,
    all: u32,
    x: f32,
    y: f32,
    z: f32,
    a: f32,
    b: f32,
    c: f32,
    mask: u32,
    membership: u32,
    sensors: u32,
    exclude: u32,
) -> i32 {
    with(w, |s| {
        s.spatial.clear();
        if !bounded(&[x, y, z, a, b, c]) || x > a || y > b || z > c {
            return None;
        }
        let bounds = Aabb::new(point![x, y, z], point![a, b, c]);
        let f = filter(s, mask, membership, sensors, exclude)?;
        s.candidates.clear();
        if all != 0 {
            s.candidates.extend(s.shapes.iter().map(|(h, _)| h));
        } else {
            if s.dirty {
                s.query.update(&s.shapes);
                s.dirty = false;
            }
            s.query.colliders_with_aabb_intersecting_aabb(&bounds, |h| {
                s.candidates.push(*h);
                true
            });
        }
        for &h in &s.candidates {
            let co = &s.shapes[h];
            if !f.test(&s.bodies, h, co) {
                continue;
            }
            let shape = co.compute_aabb();
            if all == 0 && !bounds.intersects(&shape) {
                continue;
            }
            s.spatial.push(Sample {
                owner: co.user_data as u32,
                token: token(h),
                pose: *co.position(),
                bounds: shape,
            });
        }
        s.spatial.sort_unstable_by_key(|v| (v.owner, v.token));
        Some(i32::try_from(s.spatial.len()).ok())
    })
    .unwrap_or(-1)
}

#[no_mangle]
pub extern "C" fn bsp_sample(w: u32, index: u32, field: u32) -> u64 {
    with(w, |s| {
        let v = s.spatial.get(index as usize)?;
        let p = v.pose.translation.vector;
        let q = v.pose.rotation.coords;
        let lo = v.bounds.mins;
        let hi = v.bounds.maxs;
        let pack = |a: f32, b: f32| u64::from(a.to_bits()) | (u64::from(b.to_bits()) << 32);
        Some(match field {
            0 => v.token,
            1 => u64::from(v.owner) | (u64::from(p.x.to_bits()) << 32),
            2 => pack(p.y, p.z),
            3 => pack(q.x, q.y),
            4 => pack(q.z, q.w),
            5 => pack(lo.x, lo.y),
            6 => pack(lo.z, hi.x),
            7 => pack(hi.y, hi.z),
            _ => return None,
        })
    })
}

#[cfg(test)]
mod tests {
    use crate::*;
    #[test]
    fn world_handles_are_thread_affine_and_frame_overflow_is_atomic() {
        let origin = bsp_world(0., 0., 0.);
        let threads: Vec<_> = (0..8)
            .map(|_| {
                std::thread::spawn(move || {
                    let mut ids = Vec::new();
                    for _ in 0..256 {
                        let w = bsp_world(0., 0., 0.);
                        assert_ne!(w, 0);
                        assert_eq!(bsp_step(origin, 0.01, 1), 0);
                        assert_eq!(bsp_close(origin), 0);
                        assert_eq!(bsp_close(w), 1);
                        ids.push(w);
                    }
                    ids
                })
            })
            .collect();
        let unique: std::collections::BTreeSet<_> = threads
            .into_iter()
            .flat_map(|t| t.join().unwrap())
            .collect();
        assert_eq!(unique.len(), 2048);
        with(origin, |s| {
            s.frame = u64::MAX;
            Some(())
        });
        assert_eq!(bsp_step(origin, 0.01, 1), 0);
        assert_eq!(super::bsp_frame(origin), u64::MAX);
        assert_eq!(bsp_close(origin), 1);
    }
}
