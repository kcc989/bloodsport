use super::{bounded, id, prepared::cast_status, with, World};
use rapier3d::{
    parry::query::{cast_shapes, intersection_test, ShapeCastOptions},
    prelude::*,
};
use std::sync::Mutex;

#[derive(Default)]
pub(super) struct Events(Mutex<Vec<CollisionEvent>>);
pub(super) struct Transition {
    substep: u32,
    first: u32,
    second: u32,
    flags: u32,
    left: u64,
    right: u64,
}

impl EventHandler for Events {
    fn handle_collision_event(
        &self,
        _: &RigidBodySet,
        _: &ColliderSet,
        event: CollisionEvent,
        _: Option<&ContactPair>,
    ) {
        self.0.lock().unwrap().push(event);
    }
    fn handle_contact_force_event(
        &self,
        _: Real,
        _: &RigidBodySet,
        _: &ColliderSet,
        _: &ContactPair,
        _: Real,
    ) {
    }
}

impl Events {
    pub(super) fn save(&mut self, s: &mut World, substep: u32) {
        let start = s.transitions.len();
        let key = |h: ColliderHandle| {
            s.shapes
                .get(h)
                .map(|c| c.user_data as u32)
                .unwrap_or_else(|| s.removed[&h.into_raw_parts()])
        };
        for event in self.0.get_mut().unwrap().drain(..) {
            let a = key(event.collider1());
            let b = key(event.collider2());
            s.transitions.push(Transition {
                substep,
                left: super::colliders::token(if a < b {
                    event.collider1()
                } else {
                    event.collider2()
                }),
                right: super::colliders::token(if a < b {
                    event.collider2()
                } else {
                    event.collider1()
                }),
                first: a.min(b),
                second: a.max(b),
                flags: u32::from(event.started())
                    | u32::from(event.sensor()) << 1
                    | u32::from(event.removed()) << 2,
            });
        }
        // Stable sorting retains Rapier's ordering for repeated transitions of one pair.
        s.transitions[start..].sort_by_key(|t| (t.first, t.second, t.left, t.right));
    }
}

#[no_mangle]
pub extern "C" fn bsp_event(w: u32, index: u32, field: u32) -> u32 {
    with(w, |s| {
        if field == 0 {
            return Some(s.transitions.len() as u32);
        }
        let t = s.transitions.get(index as usize)?;
        Some(match field {
            1 => t.first,
            2 => t.second,
            3 => t.substep,
            4 => t.flags,
            _ => return None,
        })
    })
}

#[no_mangle]
pub extern "C" fn bsp_push(w: u32, key: u32, mode: u32, x: f32, y: f32, z: f32) -> u32 {
    with(w, |s| {
        let body = &mut s.bodies[s.ids.get(&key)?.0];
        if !body.is_dynamic() || !bounded(&[x, y, z]) {
            return None;
        }
        match mode {
            0 => body.add_force(vector![x, y, z], true),
            1 => body.apply_impulse(vector![x, y, z], true),
            2 => body.reset_forces(true),
            3 => body.apply_torque_impulse(vector![x, y, z], true),
            4 => body.add_torque(vector![x, y, z], true),
            5 => body.reset_torques(true),
            6 => {
                body.reset_forces(true);
                body.reset_torques(true);
            }
            _ => return None,
        }
        Some(1)
    })
}

#[no_mangle]
pub extern "C" fn bsp_joint(
    w: u32,
    a: u32,
    b: u32,
    kind: u32,
    ax: f32,
    ay: f32,
    az: f32,
    bx: f32,
    by: f32,
    bz: f32,
) -> u32 {
    with(w, |s| {
        let left = s.ids.get(&a)?.0;
        let right = s.ids.get(&b)?.0;
        if a == b
            || !bounded(&[ax, ay, az, bx, by, bz])
            || !(s.bodies[left].is_dynamic() || s.bodies[right].is_dynamic())
        {
            return None;
        }
        let joint: GenericJoint = match kind {
            0 => FixedJointBuilder::new()
                .local_anchor1(point![ax, ay, az])
                .local_anchor2(point![bx, by, bz])
                .into(),
            1 => SphericalJointBuilder::new()
                .local_anchor1(point![ax, ay, az])
                .local_anchor2(point![bx, by, bz])
                .into(),
            _ => return None,
        };
        let key = id()?;
        s.links
            .insert(key, s.joints.insert(left, right, joint, true));
        Some(key)
    })
}

#[no_mangle]
pub extern "C" fn bsp_detach(w: u32, key: u32) -> u32 {
    with(w, |s| {
        s.joints.remove(s.links.remove(&key)?, true)?;
        Some(1)
    })
}

pub(super) struct Sweep {
    status: u32,
    fraction: f32,
    ordinal: u32,
    overlap_only: bool,
    point: Vector<Real>,
    token: u64,
    body: u32,
    distance: f32,
    normal: Vector<Real>,
}

// Gather every candidate before exact tests so equal-distance hits survive.
#[no_mangle]
pub extern "C" fn bsp_sphere(
    w: u32,
    x: f32,
    y: f32,
    z: f32,
    radius: f32,
    dx: f32,
    dy: f32,
    dz: f32,
    mask: u32,
    overlap: u32,
) -> i32 {
    bsp_filtered_sphere(
        w,
        x,
        y,
        z,
        radius,
        dx,
        dy,
        dz,
        mask,
        overlap,
        u32::MAX,
        1,
        0,
    )
}

#[no_mangle]
pub extern "C" fn bsp_filtered_sphere(
    w: u32,
    x: f32,
    y: f32,
    z: f32,
    radius: f32,
    dx: f32,
    dy: f32,
    dz: f32,
    mask: u32,
    overlap: u32,
    membership: u32,
    sensors: u32,
    exclude: u32,
) -> i32 {
    bsp_query_shape(
        w, x, y, z, radius, dx, dy, dz, mask, overlap, membership, sensors, exclude, 0, 0., 0.,
    )
}

#[no_mangle]
pub extern "C" fn bsp_query_shape(
    w: u32,
    x: f32,
    y: f32,
    z: f32,
    radius: f32,
    dx: f32,
    dy: f32,
    dz: f32,
    mask: u32,
    overlap: u32,
    membership: u32,
    sensors: u32,
    exclude: u32,
    kind: u32,
    b: f32,
    c: f32,
) -> i32 {
    query_shape(
        w,
        x,
        y,
        z,
        radius,
        dx,
        dy,
        dz,
        mask,
        overlap,
        membership,
        sensors,
        exclude,
        kind,
        b,
        c,
        Vector::y(),
        None,
    )
}

#[no_mangle]
pub extern "C" fn bsp_moving_query(
    w: u32,
    x: f32,
    y: f32,
    z: f32,
    radius: f32,
    dx: f32,
    dy: f32,
    dz: f32,
    mask: u32,
    count: u32,
    membership: u32,
    sensors: u32,
    exclude: u32,
    kind: u32,
    b: f32,
    c: f32,
) -> i32 {
    query_shape(
        w,
        x,
        y,
        z,
        radius,
        dx,
        dy,
        dz,
        mask,
        0,
        membership,
        sensors,
        exclude,
        kind,
        b,
        c,
        Vector::y(),
        Some(count),
    )
}

#[no_mangle]
pub extern "C" fn bsp_sweep_capsule(
    w: u32,
    x: f32,
    y: f32,
    z: f32,
    radius: f32,
    half: f32,
    ux: f32,
    uy: f32,
    uz: f32,
    dx: f32,
    dy: f32,
    dz: f32,
    mask: u32,
) -> i32 {
    if !bounded(&[ux, uy, uz]) {
        return -1;
    }
    query_shape(
        w,
        x,
        y,
        z,
        radius,
        dx,
        dy,
        dz,
        mask,
        0,
        u32::MAX,
        0,
        0,
        2,
        half,
        0.,
        vector![ux, uy, uz],
        None,
    )
}

fn query_shape(
    w: u32,
    x: f32,
    y: f32,
    z: f32,
    radius: f32,
    dx: f32,
    dy: f32,
    dz: f32,
    mask: u32,
    overlap: u32,
    membership: u32,
    sensors: u32,
    exclude: u32,
    kind: u32,
    b: f32,
    c: f32,
    up: Vector<Real>,
    moving: Option<u32>,
) -> i32 {
    with(w, |s| {
        s.hits.clear();
        if !bounded(&[x, y, z, dx, dy, dz]) || !(0.001..=10000.).contains(&radius) {
            return None;
        }
        let pos = Isometry::translation(x, y, z);
        let ball = Ball::new(radius);
        let hull;
        let cuboid;
        let capsule;
        let valid = |v| (0.001..=10000.).contains(&v);
        let shape: &dyn Shape = match kind {
            0 => &ball,
            3 => {
                hull = std::mem::take(&mut s.geometry)
                    .build(3, 1, 0., 0., 0., 0, 0)?
                    .build();
                hull.shape()
            }
            1 if valid(b) && valid(c) => {
                cuboid = Cuboid::new(vector![radius, b, c]);
                &cuboid
            }
            2 if valid(b) => {
                let end = Point::from(up.try_normalize(1e-8)? * b);
                capsule = Capsule::new(-end, end, radius);
                &capsule
            }
            _ => return None,
        };
        let half = shape.compute_local_aabb().half_extents();
        let delta = vector![dx, dy, dz];
        if exclude != 0 {
            s.ids.get(&exclude)?;
        }
        let filter = InteractionGroups::new(
            Group::from_bits_retain(membership),
            Group::from_bits_retain(mask),
        );
        let length = delta.norm();
        if let Some(count) = moving {
            let result = moving_query(s, count, exclude, sensors, filter, pos, shape, delta);
            if result.is_none() {
                s.hits.clear();
            }
            return Some(result);
        }
        if overlap == 0 && length <= 1e-8 {
            return None;
        }
        if s.dirty {
            s.query.update(&s.shapes);
            s.dirty = false;
        }
        // The swept shape is contained in the hull of the two endpoint AABBs.
        // Inflate a little to retain tangencies at large world coordinates.
        let start = pos * shape.compute_local_aabb().center();
        let end = if overlap == 0 { start + delta } else { start };
        let epsilon = 8. * f32::EPSILON * (1. + start.coords.amax() + delta.amax() + half.amax());
        let pad = half + Vector::repeat(epsilon);
        let bounds = Aabb::new(start.inf(&end) - pad, start.sup(&end) + pad);
        let candidates = &mut s.candidates;
        candidates.clear();
        #[cfg(test)]
        let scan = s.brute_force;
        #[cfg(not(test))]
        let scan = false;
        if scan {
            candidates.extend(s.shapes.iter().map(|(h, _)| h));
        } else {
            s.query.colliders_with_aabb_intersecting_aabb(&bounds, |h| {
                candidates.push(*h);
                true
            });
        }
        for &h in candidates.iter() {
            let co = &s.shapes[h];
            let body = co.user_data as u32;
            if body == exclude
                || (sensors == 0 && co.is_sensor())
                || !filter.test(co.collision_groups())
            {
                continue;
            }
            if overlap != 0 {
                match intersection_test(&pos, shape, co.position(), co.shape()) {
                    Ok(true) => s.hits.push(Sweep {
                        status: 1,
                        fraction: 0.,
                        ordinal: 0,
                        overlap_only: overlap != 0,
                        point: Vector::zeros(),
                        token: super::colliders::token(h),
                        body,
                        distance: 0.,
                        normal: Vector::zeros(),
                    }),
                    Ok(false) => (),
                    Err(_) => return None,
                }
            } else {
                match cast_shapes(
                    co.position(),
                    &Vector::zeros(),
                    co.shape(),
                    &pos,
                    &delta,
                    shape,
                    ShapeCastOptions::with_max_time_of_impact(1.),
                ) {
                    Ok(Some(hit)) => s.hits.push(Sweep {
                        status: cast_status(hit.status),
                        fraction: 0.,
                        ordinal: 0,
                        overlap_only: overlap != 0,
                        point: (co.position() * hit.witness1).coords,
                        token: super::colliders::token(h),
                        body,
                        distance: hit.time_of_impact * length,
                        normal: co.position().rotation * hit.normal1.into_inner(),
                    }),
                    Ok(None) => (),
                    Err(_) => return None,
                }
            }
        }
        s.hits.sort_by(|a, b| {
            a.distance
                .total_cmp(&b.distance)
                .then(a.body.cmp(&b.body))
                .then(a.token.cmp(&b.token))
        });
        Some(i32::try_from(s.hits.len()).ok())
    })
    .unwrap_or(-1)
}

#[no_mangle]
pub extern "C" fn bsp_hit(w: u32, index: u32, field: u32) -> u32 {
    with(w, |s| {
        let hit = s.hits.get(index as usize)?;
        Some(match field {
            0 => hit.body,
            1 => hit.distance.to_bits(),
            2..=4 => hit.normal[(field - 2) as usize].to_bits(),
            8 => hit.fraction.to_bits(),
            9 => u32::from(hit.overlap_only),
            10 => hit.ordinal,
            11 => hit.status + 1, // Zero means unavailable on earlier adapters.
            5..=7 => hit.point[(field - 5) as usize].to_bits(),
            _ => return None,
        })
    })
}

// Stage an ordered, bounded set without sharing pointers across WASM memories.
#[no_mangle]
pub extern "C" fn bsp_translation(w: u32, index: u32, body: u32, x: f32, y: f32, z: f32) -> u32 {
    with(w, |s| {
        if index == 0 {
            s.translations.clear();
        }
        if index >= 4096
            || index as usize != s.translations.len()
            || !bounded(&[x, y, z])
            || !s.ids.contains_key(&body)
            || s.translations.contains_key(&body)
        {
            s.translations.clear();
            return None;
        }
        s.translations.insert(body, (index, vector![x, y, z]));
        Some(1)
    })
}

fn moving_query(
    s: &mut World,
    count: u32,
    exclude: u32,
    sensors: u32,
    filter: InteractionGroups,
    pos: Isometry<Real>,
    shape: &dyn Shape,
    delta: Vector<Real>,
) -> Option<i32> {
    if count == 0 || count as usize != s.translations.len() {
        return None;
    }
    let bounds = shape.compute_aabb(&pos);
    let travel = delta.norm();
    // Endpoints bound each linearly translated shape in the target's frame.
    // Directly traverse the caller's shortlist, including all child colliders.
    for (&body, &(ordinal, d)) in &s.translations {
        let handle = s.ids.get(&body)?.0;
        let relative = delta - d;
        if !bounded(relative.as_slice()) {
            return None;
        }
        if body == exclude {
            continue;
        }
        let eps = 8.
            * f32::EPSILON
            * (1. + bounds.mins.coords.amax() + bounds.maxs.coords.amax() + relative.amax());
        let pad = Vector::repeat(eps);
        let swept = Aabb::new(
            bounds.mins.inf(&(bounds.mins + relative)) - pad,
            bounds.maxs.sup(&(bounds.maxs + relative)) + pad,
        );
        let overlap_only = relative.norm() <= 1e-8;
        for &h in s.bodies[handle].colliders() {
            let co = &s.shapes[h];
            if (sensors == 0 && co.is_sensor()) || !filter.test(co.collision_groups()) {
                continue;
            }
            let aabb = co.compute_aabb();
            #[cfg(test)]
            let full = s.brute_force;
            #[cfg(not(test))]
            let full = false;
            if !full && (0..3).any(|i| aabb.maxs[i] < swept.mins[i] || aabb.mins[i] > swept.maxs[i])
            {
                continue;
            }
            let (fraction, point, normal, status) = if overlap_only {
                if !intersection_test(&pos, shape, co.position(), co.shape()).ok()? {
                    continue;
                }
                (0., Vector::zeros(), Vector::zeros(), 1)
            } else {
                let Some(hit) = cast_shapes(
                    co.position(),
                    &Vector::zeros(),
                    co.shape(),
                    &pos,
                    &relative,
                    shape,
                    ShapeCastOptions::with_max_time_of_impact(1.),
                )
                .ok()?
                else {
                    continue;
                };
                let t = hit.time_of_impact;
                if !(0.0..=1.0).contains(&t) {
                    return None;
                }
                (
                    t,
                    (co.position() * hit.witness1).coords + d * t,
                    co.position().rotation * hit.normal1.into_inner(),
                    cast_status(hit.status),
                )
            };
            s.hits.push(Sweep {
                point,
                normal,
                body,
                ordinal,
                status,
                fraction,
                overlap_only,
                token: super::colliders::token(h),
                distance: travel * fraction,
            });
        }
    }
    s.hits.sort_unstable_by(|a, b| {
        a.fraction
            .partial_cmp(&b.fraction)
            .unwrap()
            .then(a.ordinal.cmp(&b.ordinal))
            .then(a.token.cmp(&b.token))
    });
    i32::try_from(s.hits.len()).ok()
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::{bsp_add, bsp_close, bsp_remove, bsp_step, bsp_velocity, bsp_world};
    use std::time::Instant;

    fn sample(
        w: u32,
        x: f32,
        y: f32,
        dx: f32,
        dy: f32,
        overlap: u32,
        mask: u32,
        exclude: u32,
        scan: bool,
    ) -> Vec<[u32; 5]> {
        with(w, |s| {
            s.brute_force = scan;
            Some(())
        });
        let n = bsp_filtered_sphere(w, x, y, 0., 0.5, dx, dy, 0., mask, overlap, 3, 0, exclude);
        assert!(n >= 0);
        (0..n as u32)
            .map(|i| std::array::from_fn(|j| bsp_hit(w, i, j as u32)))
            .collect()
    }

    #[test]
    fn relative_bounds_match_full_casts_and_reject_stale_packets() {
        let w = bsp_world(0., 0., 0.);
        let mut last = 0;
        for i in 0..128 {
            last = bsp_add(
                w,
                0,
                i % 2,
                (i % 16) as f32,
                (i / 16) as f32,
                0.,
                0.4,
                0.5,
                0.3,
                i % 2,
                0,
                1,
                3,
            );
            assert_ne!(last, 0);
            assert_eq!(
                bsp_translation(w, i, last, (i % 9) as f32 - 4., (i % 5) as f32 - 2., 0.),
                1
            );
        }
        let query = |i: u32| {
            bsp_moving_query(
                w,
                (i % 16) as f32,
                (i % 8) as f32,
                0.,
                0.3,
                (i % 11) as f32 - 5.,
                (i % 7) as f32 - 3.,
                0.,
                3,
                128,
                3,
                (i / 3) % 2,
                0,
                i % 3,
                0.25,
                0.5,
            )
        };
        for i in 0..72 {
            let run = |full| {
                with(w, |s| {
                    s.brute_force = full;
                    Some(())
                });
                let n = query(i);
                assert!(n >= 0);
                (0..n as u32)
                    .map(|j| {
                        (
                            std::array::from_fn::<_, 12, _>(|k| bsp_hit(w, j, k as u32)),
                            bsp_result_token(w, j, 1),
                        )
                    })
                    .collect::<Vec<_>>()
            };
            assert_eq!(run(false), run(true));
        }
        assert_eq!(bsp_remove(w, last), 1);
        assert_eq!(query(0), -1);
        assert_eq!(bsp_hit(w, 0, 0), 0);
        assert_eq!(bsp_translation(w, 0, last, 0., 0., 0.), 0);
        assert_eq!(query(0), -1);
        assert_eq!(bsp_close(w), 1);
    }

    #[test]
    fn index_matches_scan_across_motion_and_removal() {
        let w = bsp_world(0., 0., 0.);
        let mut handles = Vec::new();
        for i in 0..256 {
            let key = bsp_add(
                w,
                1,
                i % 2,
                (i % 16) as f32 * 2.,
                (i / 16) as f32 * 2.,
                0.,
                0.5,
                0.4,
                0.4,
                u32::from(i % 7 == 0),
                0,
                1 << (i % 2),
                3,
            );
            assert_ne!(key, 0);
            assert_eq!(bsp_velocity(w, key, 0.25, 0.5, 0.), 1);
            handles.push(key);
        }
        for phase in 0..3 {
            if phase == 1 {
                assert_eq!(bsp_step(w, 0.5, 10), 1);
            }
            if phase == 2 {
                for &key in handles.iter().step_by(5) {
                    assert_eq!(bsp_remove(w, key), 1);
                }
            }
            for i in 0..48 {
                let x = (i % 16) as f32 * 2.;
                let y = (i * 7 % 31) as f32;
                let dx = if i % 2 == 0 { 10. } else { -10. };
                for overlap in [0, 1] {
                    let run = |scan| {
                        sample(
                            w,
                            x,
                            y,
                            dx,
                            (i % 5) as f32 - 2.,
                            overlap,
                            1 + i % 3,
                            handles[1],
                            scan,
                        )
                    };
                    assert_eq!(run(false), run(true), "phase {phase}, query {i}");
                }
            }
        }
        assert_eq!(bsp_close(w), 1);
    }

    #[test]
    fn query4096() {
        let w = bsp_world(0., 0., 0.);
        for i in 0..4096 {
            assert_ne!(
                bsp_add(
                    w,
                    0,
                    0,
                    (i % 64) as f32 * 2.,
                    (i / 64) as f32 * 2.,
                    0.,
                    0.4,
                    0.,
                    0.,
                    0,
                    0,
                    1 << (i % 2),
                    3
                ),
                0
            );
        }
        let start = Instant::now();
        let expected = sample(w, 1., 4., 10., 0., 0, 1, 0, false);
        let cold = start.elapsed().as_nanos();
        assert_eq!(expected.len(), 2);
        for scan in [false, true] {
            let mut ns = Vec::new();
            for i in 0..512 {
                let t = Instant::now();
                let hits = sample(w, 1., (i % 64) as f32 * 2., 10., 0., 0, 1, 0, scan);
                ns.push(t.elapsed().as_nanos());
                assert_eq!(hits.len(), 2);
            }
            ns.sort_unstable();
            println!(
                "4096 bodies scan={scan} first indexed query {cold} ns, warm p50={} p95={} ns",
                ns[255], ns[486]
            );
        }
        assert_eq!(bsp_close(w), 1);
    }

    #[test]
    fn sensor1024() {
        let w = bsp_world(0., 0., 0.);
        for i in 0..1024 {
            let x = (i % 32) as f32 * 4.;
            let z = (i / 32) as f32 * 4.;
            assert_ne!(bsp_add(w, 0, 0, x, 0., z, 0.5, 0., 0., 1, 0, 1, 1), 0);
            let b = bsp_add(w, 1, 0, x, 0., z, 0.25, 0., 0., 0, 0, 1, 1);
            assert_eq!(bsp_velocity(w, b, 0., 4., 0.), 1);
        }
        let t = Instant::now();
        assert_eq!(bsp_step(w, 0.5, 30), 1);
        let ns = t.elapsed().as_nanos();
        assert_eq!(bsp_event(w, 0, 0), 2048);
        for i in 0..1024 {
            assert_eq!(bsp_event(w, i, 4), 3);
            assert_eq!(bsp_event(w, i + 1024, 4), 2);
            assert_eq!(bsp_event(w, i, 1), bsp_event(w, i + 1024, 1));
        }
        println!("2048 bodies, 30 substeps, 2048 ordered transitions in {ns} ns");
        assert_eq!(bsp_close(w), 1);
    }

    #[test]
    fn contact1024() {
        let w = bsp_world(0., -9.81, 0.);
        assert_ne!(
            bsp_add(w, 0, 1, 0., -0.5, 0., 100., 0.5, 100., 0, 0, 1, 1),
            0
        );
        for i in 0..1024 {
            let x = (i % 32) as f32 * 2.;
            let z = (i / 32) as f32 * 2.;
            assert_ne!(bsp_add(w, 1, 0, x, 0.49, z, 0.5, 0., 0., 0, 0, 1, 1), 0);
        }
        let t = Instant::now();
        assert_eq!(bsp_step(w, 1. / 60., 1), 1);
        let ns = t.elapsed().as_nanos();
        assert_eq!(bsp_event(w, 0, 0), 1024);
        for i in 0..1024 {
            assert_eq!(bsp_event(w, i, 4), 1);
        }
        println!("1025 bodies, 1 cold step, 1024 contact starts in {ns} ns");
        assert_eq!(bsp_close(w), 1);
    }
}

#[no_mangle]
pub extern "C" fn bsp_result_token(w: u32, index: u32, field: u32) -> u64 {
    with(w, |s| {
        Some(match field {
            0 => s.ray_token,
            1 => s.hits.get(index as usize)?.token,
            2 => s.transitions.get(index as usize)?.left,
            3 => s.transitions.get(index as usize)?.right,
            _ => return None,
        })
    })
}

impl Events {
    // A stopped pair from the graph transfer is a real end only if the
    // first subsequent solve does not start it again. Consume just that
    // first start so a later CCD exit/reentry still reaches the application.
    pub(super) fn reconcile(&mut self, stale: &mut Events) {
        let old = stale.0.get_mut().unwrap();
        if old.is_empty() {
            return;
        }
        let key = |e: &CollisionEvent| {
            let a = e.collider1().into_raw_parts();
            let b = e.collider2().into_raw_parts();
            (a.min(b), a.max(b))
        };
        let mut ended: std::collections::BTreeMap<_, _> =
            old.drain(..).map(|e| (key(&e), e)).collect();
        let actual = self.0.get_mut().unwrap();
        actual.retain(|e| !e.started() || ended.remove(&key(e)).is_none());
        actual.extend(ended.into_values());
    }
}
