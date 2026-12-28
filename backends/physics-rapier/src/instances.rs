//! Prepare one shared description, then publish an ordered set between steps.
use super::{bounded, compound, finish_removal, geometry, remove_live, reserve_ids, with, World};
use rapier3d::prelude::*;
use std::collections::BTreeSet;

#[derive(Clone)]
pub(super) struct Template {
    body: RigidBodyBuilder,
    collider: ColliderBuilder,
    mass: compound::Update,
}

impl Template {
    pub(super) fn new(
        collider: ColliderBuilder,
        kind: u32,
        sensor: u32,
        ccd: u32,
        membership: u32,
        mask: u32,
        friction: f32,
        restitution: f32,
        amount: f32,
        fixed_mass: u32,
    ) -> Option<Self> {
        if !(0.0..=100.).contains(&friction)
            || !(0.0..=1.).contains(&restitution)
            || !(1e-6..=1e6).contains(&amount)
        {
            return None;
        }
        let body = match kind {
            0 => RigidBodyBuilder::fixed(),
            1 => RigidBodyBuilder::dynamic(),
            2 => RigidBodyBuilder::kinematic_velocity_based(),
            3 => RigidBodyBuilder::kinematic_position_based(),
            _ => return None,
        }
        .ccd_enabled(ccd != 0);
        let mass =
            compound::Update::new(&*collider.shape, compound::Policy::new(amount, fixed_mass))?;
        let collider = if fixed_mass == 0 {
            collider.density(amount)
        } else {
            collider.mass(amount)
        };
        let collider = collider
            .friction(friction)
            .restitution(restitution)
            .sensor(sensor != 0)
            .active_events(ActiveEvents::COLLISION_EVENTS)
            .collision_groups(InteractionGroups::new(
                Group::from_bits_retain(membership),
                Group::from_bits_retain(mask),
            ));
        Some(Self {
            body,
            collider,
            mass,
        })
    }

    pub(super) fn insert(self, s: &mut World, key: u32, p: Vector<Real>) {
        let h = s.bodies.insert(self.body.translation(p).build());
        let co = s.shapes.insert_with_parent(
            self.collider.user_data(key.into()).build(),
            h,
            &mut s.bodies,
        );
        if s.shapes[co].shape().as_compound().is_some() {
            self.mass.apply(s, co);
            s.bodies[h].recompute_mass_properties_from_colliders(&s.shapes);
        }
        s.ids.insert(key, (h, co));
        s.dirty = true;
    }
}

#[no_mangle]
pub extern "C" fn bsp_place4(
    w: u32,
    offset: u32,
    count: u32,
    a: u32,
    ax: f32,
    ay: f32,
    az: f32,
    b: u32,
    bx: f32,
    by: f32,
    bz: f32,
    c: u32,
    cx: f32,
    cy: f32,
    cz: f32,
    d: u32,
    dx: f32,
    dy: f32,
    dz: f32,
) -> u32 {
    with(w, |s| {
        let queue = &mut s.placements;
        if offset == 0 {
            queue.clear();
        }
        if !(1..=4).contains(&count)
            || offset as usize != queue.len()
            || queue.len() + count as usize > 4096
            || !bounded(&[ax, ay, az, bx, by, bz, cx, cy, cz, dx, dy, dz])
        {
            queue.clear();
            return None;
        }
        let packet = [
            (a, vector![ax, ay, az]),
            (b, vector![bx, by, bz]),
            (c, vector![cx, cy, cz]),
            (d, vector![dx, dy, dz]),
        ];
        queue.extend_from_slice(&packet[..count as usize]);
        Some(1)
    })
}

#[no_mangle]
pub extern "C" fn bsp_publish(
    w: u32,
    count: u32,
    resource: u32,
    kind: u32,
    sensor: u32,
    ccd: u32,
    membership: u32,
    mask: u32,
    friction: f32,
    restitution: f32,
    amount: f32,
    fixed_mass: u32,
) -> u32 {
    with(w, |s| {
        let entries = std::mem::take(&mut s.placements);
        if count == 0 || count as usize != entries.len() || sensor > 1 || ccd > 1 || fixed_mass > 1
        {
            return None;
        }
        let collider =
            geometry::Geometry::default().resolve(s, 7, kind, 0., 0., 0., resource, 0)?;
        let template = Template::new(
            collider,
            kind,
            sensor,
            ccd,
            membership,
            mask,
            friction,
            restitution,
            amount,
            fixed_mass,
        )?;
        let mut seen = BTreeSet::new();
        for &(key, _) in &entries {
            if key != 0 && (!s.ids.contains_key(&key) || !seen.insert(key)) {
                return None;
            }
        }
        // Reserve the whole range in one atomic operation. No fallible
        // validation or global ID allocation remains once removal begins.
        let first = reserve_ids(count)?;
        if !seen.is_empty() {
            for &(key, _) in &entries {
                if key != 0 {
                    remove_live(s, key, true);
                }
            }
            s.rules.retain_live(&s.shapes);
            finish_removal(s);
        }
        for (i, (_, p)) in entries.into_iter().enumerate() {
            template.clone().insert(s, first + i as u32, p);
        }
        Some(first)
    })
}
