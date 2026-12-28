//! Motion targets are consumed only by a valid explicit outer step.
use super::{bounded, with};
use rapier3d::{
    na::{Quaternion, UnitQuaternion},
    prelude::*,
};

#[no_mangle]
pub extern "C" fn bsp_target(
    w: u32,
    key: u32,
    x: f32,
    y: f32,
    z: f32,
    qx: f32,
    qy: f32,
    qz: f32,
    qw: f32,
) -> u32 {
    with(w, |s| {
        let h = s.ids.get(&key)?.0;
        let body = &mut s.bodies[h];
        if body.body_type() != RigidBodyType::KinematicPositionBased
            || !bounded(&[x, y, z, qx, qy, qz, qw])
        {
            return None;
        }
        let rot = UnitQuaternion::try_new(Quaternion::new(qw, qx, qy, qz), 1e-8)?;
        let target = Isometry::from_parts(vector![x, y, z].into(), rot);
        body.set_next_kinematic_position(target);
        s.targets.insert(key, (h, *body.position(), target));
        Some(1)
    })
}

#[no_mangle]
pub extern "C" fn bsp_mass_props(
    w: u32,
    key: u32,
    mass: f32,
    x: f32,
    y: f32,
    z: f32,
    ix: f32,
    iy: f32,
    iz: f32,
    clear: u32,
) -> u32 {
    with(w, |s| {
        let body = &mut s.bodies[s.ids.get(&key)?.0];
        if !body.is_dynamic() {
            return None;
        }
        let props = if clear != 0 {
            MassProperties::default()
        } else {
            if !bounded(&[x, y, z])
                || ![mass, ix, iy, iz]
                    .into_iter()
                    .all(|n| (1e-6..=1e6).contains(&n))
                || ix > iy + iz
                || iy > ix + iz
                || iz > ix + iy
            {
                return None;
            }
            MassProperties::new(point![x, y, z], mass, vector![ix, iy, iz])
        };
        body.set_additional_mass_properties(props, true);
        body.recompute_mass_properties_from_colliders(&s.shapes);
        Some(1)
    })
}

#[no_mangle]
pub extern "C" fn bsp_ccd(w: u32, key: u32, mode: u32) -> u32 {
    with(w, |s| {
        let body = &mut s.bodies[s.ids.get(&key)?.0];
        if !body.is_dynamic() {
            return None;
        }
        if mode != 0 {
            body.enable_ccd(mode == 2);
        }
        Some(if body.is_ccd_enabled() { 2 } else { 1 })
    })
}

#[no_mangle]
pub extern "C" fn bsp_impulse_at(
    w: u32,
    key: u32,
    x: f32,
    y: f32,
    z: f32,
    px: f32,
    py: f32,
    pz: f32,
) -> u32 {
    with(w, |s| {
        let body = &mut s.bodies[s.ids.get(&key)?.0];
        if !body.is_dynamic() || !bounded(&[x, y, z, px, py, pz]) {
            return None;
        }
        body.apply_impulse_at_point(vector![x, y, z], point![px, py, pz], true);
        Some(1)
    })
}

#[no_mangle]
pub extern "C" fn bsp_release_motion(w: u32, key: u32) -> u32 {
    with(w, |s| {
        let body = &mut s.bodies[s.ids.get(&key)?.0];
        if !body.is_kinematic() || body.mass() <= 0. || !body.mass().is_finite() {
            return None;
        }
        // Discard any unconsumed pose target, preserving the last solved twist.
        let pose = *body.position();
        body.set_position(pose, true);
        s.targets.remove(&key);
        body.set_body_type(RigidBodyType::Dynamic, true);
        body.recompute_mass_properties_from_colliders(&s.shapes);
        Some(1)
    })
}
