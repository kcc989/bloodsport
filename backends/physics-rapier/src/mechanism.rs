//! Explicit per-world tuning and mechanical constraints.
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

// Offset by one so the default (zero extra iterations) is distinct from failure.
#[no_mangle]
pub extern "C" fn bsp_extra_iterations(w: u32, key: u32, write: u32, count: u32) -> u32 {
    with(w, |s| {
        let h = s.ids.get(&key)?.0;
        if !s.bodies[h].is_dynamic() {
            return None;
        }
        match write {
            0 => (),
            1 if count <= 64 => s.bodies[h].set_additional_solver_iterations(count as usize),
            _ => return None,
        }
        Some(s.bodies[h].additional_solver_iterations() as u32 + 1)
    })
}

fn activation_flags(body: &RigidBody) -> u32 {
    1 | (body.is_sleeping() as u32) << 1
        | ((body.activation().normalized_linear_threshold >= 0.) as u32) << 2
}

// One nibble per input, zero for a stale or non-dynamic body.
#[no_mangle]
pub extern "C" fn bsp_activation8(
    w: u32,
    a: u32,
    b: u32,
    c: u32,
    d: u32,
    e: u32,
    f: u32,
    g: u32,
    h: u32,
) -> u32 {
    with(w, |s| {
        let mut result = 0;
        for (i, key) in [a, b, c, d, e, f, g, h].into_iter().enumerate() {
            if let Some(&(handle, _)) = s.ids.get(&key) {
                let body = &s.bodies[handle];
                if body.is_dynamic() {
                    result |= activation_flags(body) << (4 * i);
                }
            }
        }
        Some(result)
    })
}

#[no_mangle]
pub extern "C" fn bsp_activation(w: u32, key: u32, op: u32) -> u32 {
    with(w, |s| {
        let h = s.ids.get(&key)?.0;
        if !s.bodies[h].is_dynamic() {
            return None;
        }
        match op {
            0 => (),
            1 => s.bodies[h].sleep(),
            2 => s.bodies[h].wake_up(true),
            3 | 4 => {
                let body = &mut s.bodies[h];
                *body.activation_mut() = if op == 3 {
                    RigidBodyActivation::active()
                } else {
                    RigidBodyActivation::cannot_sleep()
                };
                body.wake_up(true);
            }
            _ => return None,
        }
        // Mutable indexing marks the body modified even on a status read.
        Some(activation_flags(&s.bodies[h]))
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

fn rope(data: &GenericJoint) -> bool {
    data.locked_axes.is_empty()
        && data.coupled_axes == JointAxesMask::LIN_AXES
        && data.motor_axes.is_empty()
        && data.limits(JointAxis::LinX).is_some()
}

#[no_mangle]
pub extern "C" fn bsp_rope(
    w: u32,
    a: u32,
    b: u32,
    ax: f32,
    ay: f32,
    az: f32,
    bx: f32,
    by: f32,
    bz: f32,
    contacts: u32,
    length: f32,
) -> u32 {
    with(w, |s| {
        let left = s.ids.get(&a)?.0;
        let right = s.ids.get(&b)?.0;
        if a == b
            || !(s.bodies[left].is_dynamic() || s.bodies[right].is_dynamic())
            || contacts > 1
            || !bounded(&[ax, ay, az, bx, by, bz])
            || !(1e-6..=1e6).contains(&length)
        {
            return None;
        }
        let mut joint = RopeJoint::new(length);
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
pub extern "C" fn bsp_rope_length(w: u32, key: u32, length: f32) -> u32 {
    with(w, |s| {
        let handle = *s.links.get(&key)?;
        if !(1e-6..=1e6).contains(&length) || !rope(&s.joints.get(handle)?.data) {
            return None;
        }
        let j = s.joints.get_mut(handle)?;
        j.data.set_limits(JointAxis::LinX, [0., length]);
        s.bodies[j.body1].wake_up(true);
        s.bodies[j.body2].wake_up(true);
        Some(1)
    })
}

fn spring(data: &GenericJoint) -> bool {
    data.locked_axes.is_empty()
        && data.coupled_axes == JointAxesMask::LIN_AXES
        && data
            .motor(JointAxis::LinX)
            .is_some_and(|m| m.model == MotorModel::ForceBased)
}

fn valid_spring(rest: f32, k: f32, d: f32, cap: f32) -> bool {
    bounded(&[rest, k, d, cap]) && rest >= 1e-6 && k >= 1e-6 && d >= 0. && cap >= 1e-6
}

#[no_mangle]
pub extern "C" fn bsp_spring(
    w: u32,
    a: u32,
    b: u32,
    ax: f32,
    ay: f32,
    az: f32,
    bx: f32,
    by: f32,
    bz: f32,
    contacts: u32,
    rest: f32,
    k: f32,
    d: f32,
    cap: f32,
) -> u32 {
    with(w, |s| {
        let left = s.ids.get(&a)?.0;
        let right = s.ids.get(&b)?.0;
        // The 0.22 one-body solver calls GenericJoint::flip for a
        // nondynamic second body. It negates even radial motor targets.
        if a == b
            || !s.bodies[right].is_dynamic()
            || contacts > 1
            || !bounded(&[ax, ay, az, bx, by, bz])
            || !valid_spring(rest, k, d, cap)
        {
            return None;
        }
        let mut joint = SpringJoint::new(rest, k, d).data;
        joint
            .set_local_anchor1(point![ax, ay, az])
            .set_local_anchor2(point![bx, by, bz])
            .set_contacts_enabled(contacts != 0)
            .set_motor_max_force(JointAxis::LinX, cap);
        let key = id()?;
        s.links
            .insert(key, s.joints.insert(left, right, joint, true));
        Some(key)
    })
}

#[no_mangle]
pub extern "C" fn bsp_retune_spring(w: u32, key: u32, rest: f32, k: f32, d: f32, cap: f32) -> u32 {
    with(w, |s| {
        let handle = *s.links.get(&key)?;
        if !valid_spring(rest, k, d, cap) || !spring(&s.joints.get(handle)?.data) {
            return None;
        }
        let j = s.joints.get_mut(handle)?;
        j.data
            .set_motor_position(JointAxis::LinX, rest, k, d)
            .set_motor_max_force(JointAxis::LinX, cap);
        s.bodies[j.body1].wake_up(true);
        s.bodies[j.body2].wake_up(true);
        Some(1)
    })
}

#[no_mangle]
pub extern "C" fn bsp_drive(w: u32, key: u32, op: u32, a: f32, b: f32, c: f32, d: f32) -> u32 {
    with(w, |s| drive(s, key, op, a, b, c, d))
}

#[no_mangle]
pub extern "C" fn bsp_drive4(
    w: u32,
    k0: u32,
    k1: u32,
    k2: u32,
    k3: u32,
    op: u32,
    a: f32,
    b: f32,
    c: f32,
    d: f32,
) -> u32 {
    with(w, |s| {
        let mut accepted = 0;
        for (slot, key) in [k0, k1, k2, k3].into_iter().enumerate() {
            if key != 0 && drive(s, key, op, a, b, c, d).is_some() {
                accepted |= 1 << slot;
            }
        }
        Some(accepted)
    })
}

fn drive(s: &mut super::World, key: u32, op: u32, a: f32, b: f32, c: f32, d: f32) -> Option<u32> {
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
        if spring(&j.data) || rope(&j.data) {
            let delta =
                b.position() * j.data.local_anchor2() - a.position() * j.data.local_anchor1();
            return Some(Some(delta.norm()));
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

/// Live joint state. Resolve endpoints through their primary collider so
/// checkpoint restoration always returns handles from the destination world.
#[no_mangle]
pub extern "C" fn bsp_joint_info(w: u32, key: u32, field: u32) -> u64 {
    with(w, |s| {
        let j = s.joints.get(*s.links.get(&key)?)?;
        let data = &j.data;
        let pack = |x: f32, y: f32| u64::from(x.to_bits()) | (u64::from(y.to_bits()) << 32);
        if field == 0 {
            let owner = |b: RigidBodyHandle| {
                let primary = *s.bodies.get(b)?.colliders().first()?;
                u64::try_from(s.shapes.get(primary)?.user_data).ok()
            };
            return Some(owner(j.body1)? | (owner(j.body2)? << 32));
        }
        let (kind, axis) = if data.as_revolute().is_some() {
            (3u64, Some(JointAxis::AngX))
        } else if data.as_prismatic().is_some() {
            (4, Some(JointAxis::LinX))
        } else if data.as_fixed().is_some() {
            (1, None)
        } else if data.as_spherical().is_some() {
            (2, None)
        } else if rope(data) {
            (6, Some(JointAxis::LinX))
        } else if spring(data) {
            (5, Some(JointAxis::LinX))
        } else {
            return None;
        };
        let left = data.local_anchor1();
        let right = data.local_anchor2();
        let dir = data.local_axis1();
        let limit = axis.and_then(|a| data.limits(a));
        let motor = axis.and_then(|a| data.motor(a));
        Some(match field {
            1 => {
                kind | (u64::from(data.contacts_enabled()) << 3)
                    | (u64::from(limit.is_some()) << 4)
                    | (motor.map_or(0u64, |m| if m.stiffness == 0. { 1 } else { 2 }) << 5)
            }
            2 => pack(left.x, left.y),
            3 => pack(left.z, right.x),
            4 => pack(right.y, right.z),
            5 => pack(dir.x, dir.y),
            6 => pack(dir.z, 0.),
            7 => pack(limit?.min, limit?.max),
            8 => pack(motor?.target_pos, motor?.target_vel),
            9 => pack(motor?.stiffness, motor?.damping),
            10 => pack(motor?.max_force, 0.),
            // Raw Rapier constraint row writeback. The limit and motor
            // channels are independent of the locked axes.
            11 => pack(j.impulses[0], j.impulses[1]),
            12 => pack(j.impulses[2], j.impulses[3]),
            13 => pack(j.impulses[4], j.impulses[5]),
            14 => pack(
                limit.map_or(0., |l| l.impulse),
                motor.map_or(0., |m| m.impulse),
            ),
            15 => 1 | (u64::from(limit.is_some()) << 1) | (u64::from(motor.is_some()) << 2),
            _ => return None,
        })
    })
}
