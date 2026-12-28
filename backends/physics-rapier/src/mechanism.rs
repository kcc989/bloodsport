//! Explicit per-world tuning and single-axis constraints.
use super::{bounded, id, with};
use rapier3d::prelude::*;
use std::num::NonZeroUsize;

#[derive(Clone, Copy, serde::Serialize, serde::Deserialize)]
pub(super) struct Settings([u32; 5]);

impl Default for Settings {
    fn default() -> Self {
        Self([4, 1, 2, 0, 1])
    }
}
impl Settings {
    pub(super) fn valid(&self) -> bool {
        let [iterations, pgs, stabilize, friction, ccd] = self.0;
        (1..=64).contains(&iterations)
            && (1..=32).contains(&pgs)
            && stabilize <= 32
            && friction <= 32
            && (1..=32).contains(&ccd)
    }
    pub(super) fn params(self, dt: f32) -> IntegrationParameters {
        let [iterations, pgs, stabilize, friction, ccd] = self.0;
        IntegrationParameters {
            dt,
            num_solver_iterations: NonZeroUsize::new(iterations as usize).unwrap(),
            num_internal_pgs_iterations: pgs as usize,
            num_internal_stabilization_iterations: stabilize as usize,
            num_additional_friction_iterations: friction as usize,
            max_ccd_substeps: ccd as usize,
            ..Default::default()
        }
    }
}

#[no_mangle]
pub extern "C" fn bsp_configure(
    w: u32,
    iterations: u32,
    pgs: u32,
    stabilize: u32,
    friction: u32,
    ccd: u32,
) -> u32 {
    with(w, |s| {
        let settings = Settings([iterations, pgs, stabilize, friction, ccd]);
        if !settings.valid() {
            return None;
        }
        s.settings = settings;
        Some(1)
    })
}

#[no_mangle]
pub extern "C" fn bsp_setting(w: u32, index: u32) -> u32 {
    with(w, |s| s.settings.0.get(index as usize).copied())
}

#[no_mangle]
pub extern "C" fn bsp_activation(w: u32, key: u32, op: u32) -> u32 {
    with(w, |s| {
        let body = &mut s.bodies[s.ids.get(&key)?.0];
        if !body.is_dynamic() {
            return None;
        }
        match op {
            0 => (),
            1 => body.sleep(),
            2 => body.wake_up(true),
            3 | 4 => {
                *body.activation_mut() = if op == 3 {
                    RigidBodyActivation::active()
                } else {
                    RigidBodyActivation::cannot_sleep()
                };
                body.wake_up(true);
            }
            _ => return None,
        }
        Some(
            1 | (body.is_sleeping() as u32) << 1
                | ((body.activation().normalized_linear_threshold >= 0.) as u32) << 2,
        )
    })
}

#[no_mangle]
pub extern "C" fn bsp_axis_joint(
    w: u32,
    a: u32,
    b: u32,
    kind: u32,
    x: f32,
    y: f32,
    z: f32,
    ax: f32,
    ay: f32,
    az: f32,
    bx: f32,
    by: f32,
    bz: f32,
    contacts: u32,
) -> u32 {
    with(w, |s| {
        let left = s.ids.get(&a)?.0;
        let right = s.ids.get(&b)?.0;
        if a == b
            || !bounded(&[x, y, z, ax, ay, az, bx, by, bz])
            || !(s.bodies[left].is_dynamic() || s.bodies[right].is_dynamic())
        {
            return None;
        }
        let axis = UnitVector::try_new(vector![x, y, z], 1e-8)?;
        let mut joint: GenericJoint = match kind {
            0 => RevoluteJointBuilder::new(axis).into(),
            1 => PrismaticJointBuilder::new(axis).into(),
            _ => return None,
        };
        joint
            .set_local_anchor1(point![ax, ay, az])
            .set_local_anchor2(point![bx, by, bz])
            .set_contacts_enabled(contacts != 0);
        let key = id()?;
        s.links
            .insert(key, s.joints.insert(left, right, joint, true));
        Some(key)
    })
}

#[no_mangle]
pub extern "C" fn bsp_drive(w: u32, key: u32, op: u32, a: f32, b: f32, c: f32, d: f32) -> u32 {
    with(w, |s| {
        if !bounded(&[a, b, c, d]) {
            return None;
        }
        let joint = s.joints.get_mut(*s.links.get(&key)?)?;
        let data = &mut joint.data;
        let axis = if data.as_revolute().is_some() {
            JointAxis::AngX
        } else if data.as_prismatic().is_some() {
            JointAxis::LinX
        } else {
            return None;
        };
        let flag: JointAxesMask = axis.into();
        match op {
            0 => data.limit_axes.remove(flag),
            1 if a <= b
                && (axis == JointAxis::LinX || a.abs().max(b.abs()) <= std::f32::consts::PI) =>
            {
                data.set_limits(axis, [a, b]);
            }
            2 => data.motor_axes.remove(flag),
            3 if b > 0. && d > 0. => {
                data.set_motor_velocity(axis, a, b)
                    .set_motor_max_force(axis, d);
            }
            4 if b > 0.
                && c >= 0.
                && d > 0.
                && (axis == JointAxis::LinX || a.abs() <= std::f32::consts::PI) =>
            {
                data.set_motor_position(axis, a, b, c)
                    .set_motor_max_force(axis, d);
            }
            _ => return None,
        }
        s.bodies[joint.body1].wake_up(true);
        s.bodies[joint.body2].wake_up(true);
        Some(1)
    })
}

#[no_mangle]
pub extern "C" fn bsp_coordinate(w: u32, key: u32) -> f32 {
    with(w, |s| {
        let j = s.joints.get(*s.links.get(&key)?)?;
        let a = &s.bodies[j.body1];
        let b = &s.bodies[j.body2];
        if let Some(hinge) = j.data.as_revolute() {
            return Some(Some(hinge.angle(a.rotation(), b.rotation())));
        }
        let slider = j.data.as_prismatic()?;
        let displacement =
            b.position() * slider.local_anchor2() - a.position() * slider.local_anchor1();
        Some(Some(
            displacement.dot(&(a.rotation() * slider.local_axis1()).into_inner()),
        ))
    })
    .unwrap_or(f32::NAN)
}
