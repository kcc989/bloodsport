//! Stateless virtual capsule query. The application owns the actual transform.
use super::{bounded, with};
use rapier3d::{
    control::{CharacterAutostep, CharacterLength, KinematicCharacterController},
    prelude::*,
};

#[derive(Default)]
pub(super) struct Motion {
    delta: Vector<Real>,
    contacts: Vec<(u32, Vector<Real>)>,
}

#[no_mangle]
pub extern "C" fn bsp_move_capsule(
    w: u32,
    x: f32,
    y: f32,
    z: f32,
    dx: f32,
    dy: f32,
    dz: f32,
    seconds: f32,
    radius: f32,
    half: f32,
    ux: f32,
    uy: f32,
    uz: f32,
    offset: f32,
    step: f32,
    width: f32,
    snap: f32,
    climb: f32,
    slide: f32,
    mask: u32,
) -> u32 {
    bsp_capsule_interaction(
        w, x, y, z, dx, dy, dz, seconds, radius, half, ux, uy, uz, offset, step, width, snap,
        climb, slide, mask, 0.,
    )
}

#[no_mangle]
pub extern "C" fn bsp_capsule_interaction(
    w: u32,
    x: f32,
    y: f32,
    z: f32,
    dx: f32,
    dy: f32,
    dz: f32,
    seconds: f32,
    radius: f32,
    half: f32,
    ux: f32,
    uy: f32,
    uz: f32,
    offset: f32,
    step: f32,
    width: f32,
    snap: f32,
    climb: f32,
    slide: f32,
    mask: u32,
    mass: f32,
) -> u32 {
    with(w, |s| {
        if !bounded(&[x, y, z, dx, dy, dz, ux, uy, uz, offset, step, width, snap])
            || !(1e-6..=1.).contains(&seconds)
            || (mass != 0. && !(1e-6..=1e6).contains(&mass))
            || !(0.001..=10000.).contains(&radius)
            || !(0.001..=10000.).contains(&half)
            || !(1e-5..radius).contains(&offset)
            || step < 0.
            || width <= 0.
            || snap < 0.
            || !(0.0..=std::f32::consts::FRAC_PI_2).contains(&slide)
            || !(0.0..=slide).contains(&climb)
        {
            return None;
        }
        let up = UnitVector::try_new(vector![ux, uy, uz], 1e-8)?;
        let end = Point::from(*up * half);
        let shape = Capsule::new(-end, end, radius);
        let controller = KinematicCharacterController {
            up,
            offset: CharacterLength::Absolute(offset),
            max_slope_climb_angle: climb,
            min_slope_slide_angle: slide,
            snap_to_ground: (snap > 0.).then_some(CharacterLength::Absolute(snap)),
            autostep: (step > 0.).then_some(CharacterAutostep {
                max_height: CharacterLength::Absolute(step),
                min_width: CharacterLength::Absolute(width),
                include_dynamic_bodies: false,
            }),
            ..Default::default()
        };
        if s.dirty {
            s.query.update(&s.shapes);
            s.dirty = false;
        }
        let filter = QueryFilter::default()
            .exclude_sensors()
            .groups(InteractionGroups::new(
                Group::ALL,
                Group::from_bits_retain(mask),
            ));
        s.motion.contacts.clear();
        // Avoid accumulating GJK normal error while sliding on an isolated flat face.
        if mass == 0. {
            if let Some((body, delta)) = supported_slide(
                s,
                &filter,
                *up,
                vector![x, y, z],
                vector![dx, dy, dz],
                radius,
                half,
                offset,
            ) {
                s.motion.contacts.push((body, *up));
                s.motion.delta = delta;
                return Some(3);
            }
        }
        let mut collisions = Vec::new();
        let movement = controller.move_shape(
            seconds,
            &s.bodies,
            &s.shapes,
            &s.query,
            &shape,
            &Isometry::translation(x, y, z),
            vector![dx, dy, dz],
            filter,
            |hit| {
                if mass > 0. {
                    collisions.push(hit);
                }
                s.motion.contacts.push((
                    s.shapes[hit.handle].user_data as u32,
                    hit.hit.normal1.into_inner(),
                ));
            },
        );
        if !collisions.is_empty() {
            controller.solve_character_collision_impulses(
                seconds,
                &mut s.bodies,
                &s.shapes,
                &s.query,
                &shape,
                mass,
                &collisions,
                filter,
            );
        }
        s.motion.delta = movement.translation;
        Some(1 | (movement.grounded as u32) << 1 | (movement.is_sliding_down_slope as u32) << 2)
    })
}

#[no_mangle]
pub extern "C" fn bsp_motion(w: u32, index: u32, field: u32) -> u32 {
    with(w, |s| {
        Some(match field {
            0..=2 => s.motion.delta[field as usize].to_bits(),
            3 => s.motion.contacts.len() as u32,
            4 => s.motion.contacts.get(index as usize)?.0,
            5..=7 => s.motion.contacts.get(index as usize)?.1[(field - 5) as usize].to_bits(),
            _ => return None,
        })
    })
}

// Depenetrate explicitly before motion. Each iteration chooses the deepest
// contact, breaking ties by collider generation/slot. Never move a real body.
#[no_mangle]
pub extern "C" fn bsp_recover(
    w: u32,
    x: f32,
    y: f32,
    z: f32,
    r: f32,
    h: f32,
    ux: f32,
    uy: f32,
    uz: f32,
    offset: f32,
    mask: u32,
    limit: f32,
    iterations: u32,
) -> u32 {
    with(w, |s| {
        if !bounded(&[x, y, z, ux, uy, uz, limit])
            || limit <= 0.
            || !(1..=32).contains(&iterations)
            || !(0.001..=10000.).contains(&r)
            || !(0.001..=10000.).contains(&h)
            || !(1e-5..r).contains(&offset)
        {
            return None;
        }
        let end = Point::from(vector![ux, uy, uz].try_normalize(1e-8)? * h);
        let capsule = Capsule::new(-end, end, r);
        let filter = super::prepared::filter(s, mask, u32::MAX, 0, 0)?;
        if s.dirty {
            s.query.update(&s.shapes);
            s.dirty = false;
        }
        let mut delta = Vector::zeros();
        let mut spent = 0.;
        for attempt in 0..=iterations {
            let position = vector![x, y, z] + delta;
            if !bounded(position.as_slice()) {
                return None;
            }
            let pose = Isometry::translation(position.x, position.y, position.z);
            let bounds = capsule.compute_aabb(&pose).loosened(offset);
            s.candidates.clear();
            s.query.colliders_with_aabb_intersecting_aabb(&bounds, |h| {
                s.candidates.push(*h);
                true
            });
            s.candidates
                .sort_unstable_by_key(|c| super::colliders::token(*c));
            let mut depth = 0.;
            let mut normal = Vector::zeros();
            for &id in &s.candidates {
                let co = &s.shapes[id];
                if !filter.test(&s.bodies, id, co) {
                    continue;
                }
                if let Some(contact) = rapier3d::parry::query::contact(
                    co.position(),
                    co.shape(),
                    &pose,
                    &capsule,
                    offset,
                )
                .ok()?
                {
                    if !contact.dist.is_finite() {
                        return None;
                    }
                    if -contact.dist > depth {
                        depth = -contact.dist;
                        normal = *contact.normal1;
                    }
                }
            }
            if depth == 0. {
                s.motion.delta = delta;
                return Some(attempt + 1);
            }
            spent += depth + offset;
            if attempt == iterations || spent > limit {
                return None;
            }
            delta += normal * (depth + offset);
        }
        None
    })
}

// Finite motion of a material point, including angular travel around an offset body origin.
#[no_mangle]
pub extern "C" fn bsp_point_delta(
    w: u32,
    key: u32,
    x: f32,
    y: f32,
    z: f32,
    qx: f32,
    qy: f32,
    qz: f32,
    qw: f32,
    px: f32,
    py: f32,
    pz: f32,
) -> u32 {
    with(w, |s| {
        if !bounded(&[x, y, z, qx, qy, qz, qw, px, py, pz]) {
            return None;
        }
        let rot = rapier3d::na::UnitQuaternion::try_new(
            rapier3d::na::Quaternion::new(qw, qx, qy, qz),
            1e-8,
        )?;
        let from = Isometry::from_parts(vector![x, y, z].into(), rot);
        let to = s.bodies[s.ids.get(&key)?.0].position();
        let p = point![px, py, pz];
        s.motion.delta = to.transform_point(&from.inverse_transform_point(&p)) - p;
        Some(1)
    })
}

// Restrict the plane solution to a single solid cuboid covering the whole
// swept footprint. Rapier handles every ambiguous case, including ledges,
// slopes, push, kinematic friction and any other possible collision.
fn supported_slide(
    s: &super::World,
    filter: &QueryFilter,
    up: Vector<Real>,
    start: Vector<Real>,
    requested: Vector<Real>,
    radius: Real,
    half: Real,
    offset: Real,
) -> Option<(u32, Vector<Real>)> {
    let down = -up.dot(&requested);
    if down <= 0.0 {
        return None;
    }
    let tangent = requested + up * down;
    let end = start + tangent;
    let pad = up.abs() * half + Vector::repeat(radius + offset + 1e-5);
    let bounds = Aabb::new(
        Point::from(start.inf(&end) - pad),
        Point::from(start.sup(&end) + pad),
    );
    let mut candidate = None;
    let mut multiple = false;
    s.query
        .colliders_with_aabb_intersecting_aabb(&bounds, |handle| {
            let c = &s.shapes[*handle];
            if filter.test(&s.bodies, *handle, c) && c.compute_aabb().intersects(&bounds) {
                if candidate.is_some() {
                    multiple = true;
                    return false;
                }
                candidate = Some(c);
            }
            true
        });
    if multiple {
        return None;
    }
    let c = candidate?;
    if s.bodies[c.parent()?].is_kinematic() {
        return None;
    }
    let extents = c.shape().as_cuboid()?.half_extents;
    let pose = c.position();
    let local_up = pose.rotation.inverse_transform_vector(&up);
    let axis = local_up.iamax();
    let sign = local_up[axis].signum();
    let a = pose.inverse_transform_point(&Point::from(start));
    let b = pose.inverse_transform_point(&Point::from(end));
    for i in 0..3 {
        if i != axis
            && (local_up[i].abs() > 1e-6
                || a[i].abs().max(b[i].abs()) + radius + offset > extents[i])
        {
            return None;
        }
    }
    let gap = a[axis] * sign - extents[axis] - half - radius;
    if gap < 0. || gap > offset + 1e-5 || gap - offset > down {
        return None;
    }
    Some((c.user_data as u32, tangent - up * (gap - offset).max(0.)))
}
