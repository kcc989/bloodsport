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
