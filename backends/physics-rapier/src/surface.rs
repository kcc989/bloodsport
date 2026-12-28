//! Declarative pair hooks. No foreign callbacks while World is mutably borrowed.
use super::{bounded, colliders::token, with};
use rapier3d::prelude::*;
use std::collections::BTreeMap;

#[derive(Clone, serde::Serialize, serde::Deserialize)]
struct Override {
    friction: f32,
    restitution: f32,
    belt: Vector<Real>,
}
impl Override {
    fn valid(&self) -> bool {
        (0.0..=100.).contains(&self.friction)
            && (0.0..=1.).contains(&self.restitution)
            && bounded(self.belt.as_slice())
    }
}
#[derive(Default, Clone, serde::Serialize, serde::Deserialize)]
pub(super) struct Rules(BTreeMap<(u64, u64), Override>);

impl Rules {
    pub(super) fn empty(&self) -> bool {
        self.0.is_empty()
    }
    pub(super) fn forget(&mut self, h: ColliderHandle) {
        let t = token(h);
        self.0.retain(|&(a, b), _| a != t && b != t);
    }
    pub(super) fn retain_live(&mut self, shapes: &ColliderSet) {
        let live = |t: u64| {
            shapes.contains(ColliderHandle::from_raw_parts(
                (t as u32).wrapping_sub(1),
                (t >> 32) as u32,
            ))
        };
        self.0.retain(|&(a, b), _| live(a) && live(b));
    }
    pub(super) fn valid(&self, shapes: &ColliderSet) -> bool {
        let resolve = |t: u64| {
            shapes.get(ColliderHandle::from_raw_parts(
                (t as u32).wrapping_sub(1),
                (t >> 32) as u32,
            ))
        };
        self.0.len() <= 4096
            && self.0.iter().all(|(&(a, b), r)| {
                let (Some(left), Some(right)) = (resolve(a), resolve(b)) else {
                    return false;
                };
                a < b
                    && left.parent() != right.parent()
                    && !left.is_sensor()
                    && !right.is_sensor()
                    && r.valid()
            })
    }
}
impl PhysicsHooks for Rules {
    fn modify_solver_contacts(&self, ctx: &mut ContactModificationContext) {
        let a = token(ctx.collider1);
        let b = token(ctx.collider2);
        let Some(r) = self.0.get(&(a.min(b), a.max(b))) else {
            return;
        };
        let v = if a < b { r.belt } else { -r.belt };
        let tangent = v - *ctx.normal * v.dot(ctx.normal);
        for contact in ctx.solver_contacts.iter_mut() {
            contact.friction = r.friction;
            contact.restitution = r.restitution;
            contact.tangent_velocity = tangent;
        }
    }
}

#[no_mangle]
pub extern "C" fn bsp_override(
    w: u32,
    first: u32,
    a: u64,
    second: u32,
    b: u64,
    clear: u32,
    friction: f32,
    restitution: f32,
    x: f32,
    y: f32,
    z: f32,
) -> u32 {
    with(w, |s| {
        let left = s.resolve(first, a)?;
        let right = s.resolve(second, b)?;
        if first == second || s.shapes[left].is_sensor() || s.shapes[right].is_sensor() {
            return None;
        }
        let k = (a.min(b), a.max(b));
        if clear != 0 {
            s.rules.0.remove(&k)?;
        } else {
            let belt = vector![x, y, z];
            let rule = Override {
                friction,
                restitution,
                belt: if a < b { belt } else { -belt },
            };
            if !rule.valid() || (s.rules.0.len() >= 4096 && !s.rules.0.contains_key(&k)) {
                return None;
            }
            s.rules.0.insert(k, rule);
        }
        for h in [left, right] {
            let c = &mut s.shapes[h];
            c.set_active_hooks(ActiveHooks::MODIFY_SOLVER_CONTACTS);
            s.bodies[c.parent()?].wake_up(true);
        }
        Some(1)
    })
}

#[no_mangle]
pub extern "C" fn bsp_locks(w: u32, key: u32, mask: u32) -> u32 {
    with(w, |s| {
        let body = &mut s.bodies[s.ids.get(&key)?.0];
        if !body.is_dynamic() {
            return None;
        }
        if mask != 64 {
            let flags = LockedAxes::from_bits(u8::try_from(mask).ok()?)?;
            body.set_locked_axes(flags, true);
            let mut v = *body.linvel();
            let mut r = *body.angvel();
            for i in 0..3 {
                if mask & (1 << i) != 0 {
                    v[i] = 0.;
                }
                if mask & (8 << i) != 0 {
                    r[i] = 0.;
                }
            }
            body.set_linvel(v, true);
            body.set_angvel(r, true);
        }
        Some(1 + u32::from(body.locked_axes().bits()))
    })
}

#[no_mangle]
pub extern "C" fn bsp_at_point(w: u32, key: u32, x: f32, y: f32, z: f32, i: u32) -> f32 {
    with(w, |s| {
        if i >= 3 || !bounded(&[x, y, z]) {
            return None;
        }
        let rb = &s.bodies[s.ids.get(&key)?.0];
        // A kinematic body outside active dynamic islands can have a stale
        // cached world COM. Use the sampled pose and its local mass center.
        let center = rb.position() * rb.mass_properties().local_mprops.local_com;
        let velocity = rb.linvel() + rb.angvel().cross(&(point![x, y, z] - center));
        Some(Some(velocity[i as usize]))
    })
    .unwrap_or(f32::NAN)
}
