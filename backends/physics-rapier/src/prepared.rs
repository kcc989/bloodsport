//! Owned hulls and scratch results are query resources, excluded from snapshots.
use super::{bounded, colliders::token, id, with, World};
use rapier3d::{
    na::{Quaternion, UnitQuaternion},
    parry::query::{
        cast_shapes, cast_shapes_nonlinear, NonlinearRigidMotion, ShapeCastOptions, ShapeCastStatus,
    },
    prelude::*,
};

pub(super) fn cast_status(status: ShapeCastStatus) -> u32 {
    match status {
        ShapeCastStatus::Converged => 0,
        ShapeCastStatus::PenetratingOrWithinTargetDist => 1,
        ShapeCastStatus::OutOfIterations => 2,
        ShapeCastStatus::Failed => 3,
    }
}

pub(super) struct Detail {
    body: u32,
    collider: u64,
    t: f32,
    normal: Vector<Real>,
    point: Point<Real>,
    moving: Point<Real>,
    status: u32,
    part: u32,
}
fn order(hits: &mut [Detail]) {
    hits.sort_unstable_by(|a, b| {
        a.t.total_cmp(&b.t)
            .then(a.body.cmp(&b.body))
            .then(a.collider.cmp(&b.collider))
    });
}
pub(super) fn filter(
    s: &World,
    mask: u32,
    membership: u32,
    sensors: u32,
    exclude: u32,
) -> Option<QueryFilter<'static>> {
    let mut f = QueryFilter::default().groups(InteractionGroups::new(
        Group::from_bits_retain(membership),
        Group::from_bits_retain(mask),
    ));
    if sensors == 0 {
        f = f.exclude_sensors();
    }
    if exclude != 0 {
        f = f.exclude_rigid_body(s.ids.get(&exclude)?.0);
    }
    Some(f)
}
pub(super) const MAX_HULLS: usize = 4096;

pub(super) fn retain_hull(s: &mut World, shape: SharedShape) -> Option<u32> {
    if s.hulls.len() >= MAX_HULLS {
        return None;
    }
    shape.as_support_map()?;
    let key = id()?;
    s.hulls.insert(key, shape);
    Some(key)
}

#[no_mangle]
pub extern "C" fn bsp_hull(w: u32, key: u32) -> u32 {
    with(w, |s| {
        if key != 0 {
            return s.hulls.remove(&key).map(|_| 1);
        }
        if s.hulls.len() >= MAX_HULLS {
            return None;
        }
        let shape = std::mem::take(&mut s.geometry)
            .build(3, 1, 0., 0., 0., 0, 0)?
            .build();
        retain_hull(s, shape.shared_shape().clone())
    })
}

#[no_mangle]
pub extern "C" fn bsp_cast_hull(
    w: u32,
    key: u32,
    x: f32,
    y: f32,
    z: f32,
    qx: f32,
    qy: f32,
    qz: f32,
    qw: f32,
    dx: f32,
    dy: f32,
    dz: f32,
    ax: f32,
    ay: f32,
    az: f32,
    mask: u32,
    membership: u32,
    sensors: u32,
    exclude: u32,
) -> i32 {
    with(w, |s| {
        s.details.clear();
        if !bounded(&[x, y, z, qx, qy, qz, qw, dx, dy, dz, ax, ay, az]) {
            return None;
        }
        let shape = s.hulls.get(&key)?;
        let rot = UnitQuaternion::try_new(Quaternion::new(qw, qx, qy, qz), 1e-8)?;
        let pose = Isometry::from_parts(vector![x, y, z].into(), rot);
        let delta = vector![dx, dy, dz];
        let spin = vector![ax, ay, az];
        if spin.norm() > std::f32::consts::PI || (spin == Vector::zeros() && delta.norm() <= 1e-8) {
            return None;
        }
        let motion = NonlinearRigidMotion::new(pose, Point::origin(), delta, spin);
        let f = filter(s, mask, membership, sensors, exclude)?;
        if s.dirty {
            s.query.update(&s.shapes);
            s.dirty = false;
        }
        // Include the entire rotation arc, including eccentric hulls.
        let local = shape.compute_local_aabb();
        let radius = local.mins.coords.abs().sup(&local.maxs.coords.abs()).norm();
        let pad = Vector::repeat(
            radius
                + 8. * f32::EPSILON * (1. + radius + delta.amax() + pose.translation.vector.amax()),
        );
        let p = point![x, y, z];
        let bounds = Aabb::new(p.inf(&(p + delta)) - pad, p.sup(&(p + delta)) + pad);
        s.candidates.clear();
        s.query.colliders_with_aabb_intersecting_aabb(&bounds, |h| {
            s.candidates.push(*h);
            true
        });
        for &h in &s.candidates {
            let co = &s.shapes[h];
            if !f.test(&s.bodies, h, co) {
                continue;
            }
            let result = if spin == Vector::zeros() {
                cast_shapes(
                    co.position(),
                    &Vector::zeros(),
                    co.shape(),
                    &pose,
                    &delta,
                    shape.as_ref(),
                    ShapeCastOptions::with_max_time_of_impact(1.),
                )
            } else {
                cast_shapes_nonlinear(
                    &NonlinearRigidMotion::constant_position(*co.position()),
                    co.shape(),
                    &motion,
                    shape.as_ref(),
                    0.,
                    1.,
                    true,
                )
            };
            if let Some(hit) = result.ok()? {
                let t = hit.time_of_impact;
                s.details.push(Detail {
                    body: co.user_data as u32,
                    collider: token(h),
                    t,
                    normal: co.position().rotation * hit.normal1.into_inner(),
                    point: co.position() * hit.witness1,
                    moving: motion.position_at_time(t) * hit.witness2,
                    status: cast_status(hit.status),
                    part: 0,
                });
            }
        }
        order(&mut s.details);
        Some(i32::try_from(s.details.len()).ok())
    })
    .unwrap_or(-1)
}

#[no_mangle]
pub extern "C" fn bsp_all_rays(
    w: u32,
    mask: u32,
    membership: u32,
    sensors: u32,
    exclude: u32,
    count: u32,
    x: f32,
    y: f32,
    z: f32,
    dx: f32,
    dy: f32,
    dz: f32,
    max: f32,
    u: f32,
    v: f32,
    r: f32,
    du: f32,
    dv: f32,
    dr: f32,
    limit: f32,
) -> u64 {
    with(w, |s| {
        s.details.clear();
        let f = filter(s, mask, membership, sensors, exclude)?;
        if s.dirty {
            s.query.update(&s.shapes);
            s.dirty = false;
        }
        let mut counts = 0;
        for (i, [x, y, z, a, b, c, m]) in [[x, y, z, dx, dy, dz, max], [u, v, r, du, dv, dr, limit]]
            .into_iter()
            .take(count as usize)
            .enumerate()
        {
            if !bounded(&[x, y, z, a, b, c, m]) || m < 0. {
                return None;
            }
            let ray = Ray::new(point![x, y, z], vector![a, b, c].try_normalize(1e-8)?);
            let start = s.details.len();
            s.query
                .intersections_with_ray(&s.bodies, &s.shapes, &ray, m, true, f, |h, hit| {
                    let point = ray.point_at(hit.time_of_impact);
                    s.details.push(Detail {
                        body: s.shapes[h].user_data as u32,
                        collider: token(h),
                        t: hit.time_of_impact,
                        normal: hit.normal,
                        point,
                        moving: point,
                        status: 0,
                        part: 0,
                    });
                    true
                });
            order(&mut s.details[start..]);
            counts |= ((s.details.len() - start + 1) as u64) << (32 * i);
        }
        Some(counts)
    })
}
#[no_mangle]
pub extern "C" fn bsp_detail(w: u32, i: u32, field: u32) -> u64 {
    with(w, |s| {
        let h = s.details.get(i as usize)?;
        let pack = |a: u32, b: u32| u64::from(a) | (u64::from(b) << 32);
        Some(match field {
            0 => h.collider,
            1 => pack(h.body, h.t.to_bits()),
            2 => pack(h.normal.x.to_bits(), h.normal.y.to_bits()),
            3 => pack(h.normal.z.to_bits(), h.point.x.to_bits()),
            4 => pack(h.point.y.to_bits(), h.point.z.to_bits()),
            5 => pack(h.moving.x.to_bits(), h.moving.y.to_bits()),
            6 => pack(h.moving.z.to_bits(), h.status),
            7 => h.part as u64,
            _ => return None,
        })
    })
}

// Translation only. Probe one convex child at a time so voids remain open.
// Keep the earliest hit per target, breaking exact ties by input ordinal.
#[no_mangle]
pub extern "C" fn bsp_cast_compound(
    w: u32,
    key: u32,
    x: f32,
    y: f32,
    z: f32,
    qx: f32,
    qy: f32,
    qz: f32,
    qw: f32,
    dx: f32,
    dy: f32,
    dz: f32,
    mask: u32,
    membership: u32,
    sensors: u32,
    exclude: u32,
) -> i32 {
    with(w, |s| {
        s.details.clear();
        if !bounded(&[x, y, z, qx, qy, qz, qw, dx, dy, dz]) {
            return None;
        }
        let delta = vector![dx, dy, dz];
        if delta.norm() <= 1e-8 {
            return None;
        }
        let rot = UnitQuaternion::try_new(Quaternion::new(qw, qx, qy, qz), 1e-8)?;
        let root = Isometry::from_parts(vector![x, y, z].into(), rot);
        let shape = super::geometry::compound(s, key)?;
        let parts = shape.as_compound()?.shapes();
        let f = filter(s, mask, membership, sensors, exclude)?;
        if s.dirty {
            s.query.update(&s.shapes);
            s.dirty = false;
        }
        let mut earliest = std::collections::BTreeMap::<u64, Detail>::new();
        for (part, (local, child)) in parts.iter().enumerate() {
            let pose = root * local;
            let start = child.compute_aabb(&pose);
            let pad = Vector::repeat(
                8. * f32::EPSILON
                    * (1. + delta.amax() + start.mins.coords.amax().max(start.maxs.coords.amax())),
            );
            let bounds = Aabb::new(
                start.mins.inf(&(start.mins + delta)) - pad,
                start.maxs.sup(&(start.maxs + delta)) + pad,
            );
            s.candidates.clear();
            s.query.colliders_with_aabb_intersecting_aabb(&bounds, |h| {
                s.candidates.push(*h);
                true
            });
            for &h in &s.candidates {
                let co = &s.shapes[h];
                if !f.test(&s.bodies, h, co) {
                    continue;
                }
                let Some(hit) = cast_shapes(
                    co.position(),
                    &Vector::zeros(),
                    co.shape(),
                    &pose,
                    &delta,
                    child.as_ref(),
                    ShapeCastOptions::with_max_time_of_impact(1.),
                )
                .ok()?
                else {
                    continue;
                };
                // An unresolved part could precede even a converged hit.
                if matches!(
                    hit.status,
                    ShapeCastStatus::Failed | ShapeCastStatus::OutOfIterations
                ) {
                    return None;
                }
                let t = hit.time_of_impact;
                let collider = token(h);
                if !(0.0..=1.0).contains(&t) {
                    return None;
                }
                if earliest.get(&collider).is_some_and(|old| old.t <= t) {
                    continue;
                }
                earliest.insert(
                    collider,
                    Detail {
                        body: co.user_data as u32,
                        collider,
                        t,
                        normal: co.position().rotation * hit.normal1.into_inner(),
                        point: co.position() * hit.witness1,
                        moving: pose * hit.witness2 + delta * t,
                        status: cast_status(hit.status),
                        part: part as u32,
                    },
                );
            }
        }
        s.details.extend(earliest.into_values());
        order(&mut s.details);
        Some(i32::try_from(s.details.len()).ok())
    })
    .unwrap_or(-1)
}
