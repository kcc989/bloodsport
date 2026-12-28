//! Each collider token combines Rapier's slot and generation. Always check the
//! globally unique parent ID too: different worlds can reuse the same slot.
use super::{bounded, compound, with, World};
use rapier3d::{
    na::{Quaternion, UnitQuaternion},
    prelude::*,
};

pub(super) fn token(h: ColliderHandle) -> u64 {
    let (i, g) = h.into_raw_parts();
    (u64::from(g) << 32) | (u64::from(i) + 1)
}

impl World {
    pub(super) fn resolve(&self, parent: u32, t: u64) -> Option<ColliderHandle> {
        let h = ColliderHandle::from_raw_parts((t as u32).checked_sub(1)?, (t >> 32) as u32);
        (self.shapes.get(h)?.parent() == Some(self.ids.get(&parent)?.0)).then_some(h)
    }
}

#[no_mangle]
pub extern "C" fn bsp_child(
    w: u32,
    key: u32,
    shape: u32,
    x: f32,
    y: f32,
    z: f32,
    qx: f32,
    qy: f32,
    qz: f32,
    qw: f32,
    a: f32,
    b: f32,
    c: f32,
    sensor: u32,
    membership: u32,
    mask: u32,
    rows: u32,
    cols: u32,
    friction: f32,
    restitution: f32,
    amount: f32,
    fixed_mass: u32,
) -> u64 {
    with(w, |s| {
        let h = s.ids.get(&key)?.0;
        let data = std::mem::take(&mut s.geometry);
        if !bounded(&[x, y, z, qx, qy, qz, qw, a, b, c])
            || !(0.0..=100.).contains(&friction)
            || !(0.0..=1.).contains(&restitution)
            || !(0.0..=1e6).contains(&amount)
            || (amount != 0. && amount < 1e-6)
            || (fixed_mass != 0 && amount == 0.)
        {
            return None;
        }
        let rotation = UnitQuaternion::try_new(Quaternion::new(qw, qx, qy, qz), 1e-8)?;
        let kind = if s.bodies[h].is_fixed() { 0 } else { 1 };
        let builder = data.resolve(s, shape, kind, a, b, c, rows, cols)?;
        let mass =
            compound::Update::new(&*builder.shape, compound::Policy::new(amount, fixed_mass))?;
        let collider = if fixed_mass == 0 {
            builder.density(amount)
        } else {
            builder.mass(amount)
        };
        let co = s.shapes.insert_with_parent(
            collider
                .position(Isometry::from_parts(vector![x, y, z].into(), rotation))
                .friction(friction)
                .restitution(restitution)
                .sensor(sensor != 0)
                .collision_groups(InteractionGroups::new(
                    Group::from_bits_retain(membership),
                    Group::from_bits_retain(mask),
                ))
                .active_events(ActiveEvents::COLLISION_EVENTS)
                .user_data(key.into())
                .build(),
            h,
            &mut s.bodies,
        );
        mass.apply(s, co);
        s.bodies[h].recompute_mass_properties_from_colliders(&s.shapes);
        s.bodies[h].wake_up(true);
        s.dirty = true;
        Some(token(co))
    })
}

#[no_mangle]
pub extern "C" fn bsp_collider_at(w: u32, key: u32, index: u32) -> u64 {
    with(w, |s| {
        Some(token(
            *s.bodies[s.ids.get(&key)?.0]
                .colliders()
                .get(index as usize)?,
        ))
    })
}

#[no_mangle]
pub extern "C" fn bsp_remove_child(w: u32, key: u32, t: u64) -> u32 {
    with(w, |s| {
        let h = s.resolve(key, t)?;
        let (parent, primary) = s.ids[&key];
        if h == primary {
            return None;
        }
        s.shapes.remove(h, &mut s.islands, &mut s.bodies, true)?;
        s.removed.insert(h.into_raw_parts(), key);
        s.rules.forget(h);
        s.revisions.remove(&t);
        s.refresh.remove(&h.into_raw_parts());
        s.compound_mass.remove(&h.into_raw_parts());
        s.bodies[parent].recompute_mass_properties_from_colliders(&s.shapes);
        s.dirty = true;
        Some(1)
    })
}

pub(super) struct PointSample {
    manifold: u32,
    normal: Vector<Real>,
    point: Point<Real>,
    separation: f32,
    friction: f32,
    restitution: f32,
}

#[no_mangle]
pub extern "C" fn bsp_contacts(w: u32, a: u32, first: u64, b: u32, second: u64) -> i32 {
    with(w, |s| {
        s.contacts.clear();
        let left = s.resolve(a, first)?;
        let right = s.resolve(b, second)?;
        if let Some(pair) = s.narrow.contact_pair(left, right) {
            for (i, m) in pair.manifolds.iter().enumerate() {
                let normal = if pair.collider1 == left {
                    m.data.normal
                } else {
                    -m.data.normal
                };
                for p in &m.data.solver_contacts {
                    s.contacts.push(PointSample {
                        manifold: i as u32,
                        normal,
                        point: p.point,
                        separation: p.dist,
                        friction: p.friction,
                        restitution: p.restitution,
                    });
                }
            }
        }
        Some(i32::try_from(s.contacts.len()).ok())
    })
    .unwrap_or(-1)
}

#[no_mangle]
pub extern "C" fn bsp_contact(w: u32, index: u32, field: u32) -> u32 {
    with(w, |s| {
        let p = s.contacts.get(index as usize)?;
        Some(match field {
            0 => p.manifold,
            1..=3 => p.normal[(field - 1) as usize].to_bits(),
            4..=6 => p.point[(field - 4) as usize].to_bits(),
            7 => p.separation.to_bits(),
            8 => p.friction.to_bits(),
            9 => p.restitution.to_bits(),
            _ => return None,
        })
    })
}

// Modes 0/1 read membership/mask, 2 sets both. High bit 32 distinguishes
// a valid empty group from a stale handle without reserving any group bit.
#[no_mangle]
pub extern "C" fn bsp_groups(
    w: u32,
    parent: u32,
    t: u64,
    solver: u32,
    op: u32,
    membership: u32,
    mask: u32,
) -> u64 {
    with(w, |s| {
        let h = s.resolve(parent, t)?;
        let co = &mut s.shapes[h];
        let groups = if solver == 0 {
            co.collision_groups()
        } else {
            co.solver_groups()
        };
        match op {
            0 => Some((1u64 << 32) | u64::from(groups.memberships.bits())),
            1 => Some((1u64 << 32) | u64::from(groups.filter.bits())),
            2 => {
                let next = InteractionGroups::new(
                    Group::from_bits_retain(membership),
                    Group::from_bits_retain(mask),
                );
                if solver == 0 {
                    co.set_collision_groups(next);
                } else {
                    co.set_solver_groups(next);
                }
                s.bodies[s.ids.get(&parent)?.0].wake_up(true);
                Some(1)
            }
            _ => None,
        }
    })
}

/// Sum normal impulses across manifold points. Use the collider token and
/// parent together because separate worlds may reuse the same collider slot.
#[no_mangle]
pub extern "C" fn bsp_normal_impulse(w: u32, a: u32, first: u64, b: u32, second: u64) -> f32 {
    with(w, |s| {
        let left = s.resolve(a, first)?;
        let right = s.resolve(b, second)?;
        Some(Some(
            s.narrow
                .contact_pair(left, right)
                .filter(|pair| pair.has_any_active_contact)
                .map_or(0., |pair| pair.total_impulse_magnitude()),
        ))
    })
    .unwrap_or(f32::NAN)
}

/// Return mass in kg as bits, reserving a NaN for invalid handles (zero is valid).
#[no_mangle]
pub extern "C" fn bsp_child_mass(w: u32, key: u32, token: u64) -> u32 {
    with(w, |s| {
        let h = s.resolve(key, token)?;
        Some(Some(s.shapes[h].mass().to_bits()))
    })
    .unwrap_or(f32::NAN.to_bits())
}

#[no_mangle]
pub extern "C" fn bsp_set_child_mass(
    w: u32,
    key: u32,
    token: u64,
    amount: f32,
    fixed_mass: u32,
) -> u32 {
    with(w, |s| {
        let h = s.resolve(key, token)?;
        let parent = s.ids[&key].0;
        if !s.bodies[parent].is_dynamic() || !(1e-6..=1e6).contains(&amount) || fixed_mass > 1 {
            return None;
        }
        compound::Update::new(
            s.shapes[h].shape(),
            compound::Policy::new(amount, fixed_mass),
        )?
        .apply(s, h);
        // A caller can apply an impulse before the next pipeline update.
        let body = &mut s.bodies[parent];
        body.recompute_mass_properties_from_colliders(&s.shapes);
        body.wake_up(true);
        Some(1)
    })
}
