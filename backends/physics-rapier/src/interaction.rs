use super::{bounded, id, with, World};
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
                first: a.min(b),
                second: a.max(b),
                flags: u32::from(event.started())
                    | u32::from(event.sensor()) << 1
                    | u32::from(event.removed()) << 2,
            });
        }
        // Stable sorting retains Rapier's ordering for repeated transitions of one pair.
        s.transitions[start..].sort_by_key(|t| (t.first, t.second));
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
    body: u32,
    distance: f32,
    normal: Vector<Real>,
}

// Enumerate all matching colliders to retain ties. This is a linear query;
// acceleration of large scenes is left for a separate measured change.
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
    with(w, |s| {
        s.hits.clear();
        if !bounded(&[x, y, z, dx, dy, dz]) || !(0.001..=10000.).contains(&radius) {
            return None;
        }
        let pos = Isometry::translation(x, y, z);
        let ball = Ball::new(radius);
        let delta = vector![dx, dy, dz];
        if exclude != 0 {
            s.ids.get(&exclude)?;
        }
        let filter = InteractionGroups::new(
            Group::from_bits_retain(membership),
            Group::from_bits_retain(mask),
        );
        let length = delta.norm();
        if overlap == 0 && length <= 1e-8 {
            return None;
        }
        for (&body, &(_, h)) in &s.ids {
            let co = &s.shapes[h];
            if body == exclude
                || (sensors == 0 && co.is_sensor())
                || !filter.test(co.collision_groups())
            {
                continue;
            }
            if overlap != 0 {
                match intersection_test(&pos, &ball, co.position(), co.shape()) {
                    Ok(true) => s.hits.push(Sweep {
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
                    &ball,
                    ShapeCastOptions::with_max_time_of_impact(1.),
                ) {
                    Ok(Some(hit)) => s.hits.push(Sweep {
                        body,
                        distance: hit.time_of_impact * length,
                        normal: co.position().rotation * hit.normal1.into_inner(),
                    }),
                    Ok(None) => (),
                    Err(_) => return None,
                }
            }
        }
        s.hits
            .sort_by(|a, b| a.distance.total_cmp(&b.distance).then(a.body.cmp(&b.body)));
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
            _ => return None,
        })
    })
}
