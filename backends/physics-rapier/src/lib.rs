//! Scalar C ABI shared by native Blood and a second WebAssembly instance.
use rapier3d::prelude::*;
mod batch;
mod capsule;
mod checkpoint;
mod clearance;
mod colliders;
mod compound;
mod contact_graph;
mod debug;
mod gather;
mod geometry;
mod interaction;
mod mechanism;
mod motion;
mod persistence;
mod prepared;
mod spatial;
mod surface;
use interaction::{Events, Sweep, Transition};
use std::{
    cell::RefCell,
    collections::BTreeMap,
    sync::atomic::{AtomicU32, Ordering},
};

#[derive(Default, serde::Serialize, serde::Deserialize)]
struct World {
    gravity: Vector<Real>,
    #[serde(skip)]
    settings: mechanism::Settings,
    #[serde(skip)]
    resources: BTreeMap<u32, geometry::Stored>,
    #[serde(skip)]
    revisions: BTreeMap<u64, u64>,
    #[serde(skip)]
    recipe: Vec<compound::Entry>,
    #[serde(skip)]
    removals: (u32, Vec<u32>),
    #[serde(skip)]
    compound_mass: BTreeMap<(u32, u32), compound::Policy>,
    #[serde(skip)]
    refresh: std::collections::BTreeSet<(u32, u32)>,
    #[serde(skip)]
    blockers: Vec<(u32, u64)>,
    #[serde(skip)]
    hulls: BTreeMap<u32, SharedShape>,
    #[serde(skip)]
    details: Vec<prepared::Detail>,
    #[serde(skip)]
    spatial: Vec<spatial::Sample>,
    #[serde(skip)]
    gather: gather::Gather,
    #[serde(skip)]
    frame: u64,
    #[serde(skip)]
    rules: surface::Rules,
    #[serde(skip)]
    targets: BTreeMap<u32, (RigidBodyHandle, Isometry<Real>, Isometry<Real>)>,
    #[serde(skip)]
    geometry: geometry::Geometry,
    #[serde(skip)]
    previous: BTreeMap<u32, u32>,
    #[serde(skip)]
    pipeline: PhysicsPipeline,
    islands: IslandManager,
    broad: BroadPhaseMultiSap,
    narrow: NarrowPhase,
    bodies: RigidBodySet,
    shapes: ColliderSet,
    joints: ImpulseJointSet,
    links: BTreeMap<u32, ImpulseJointHandle>,
    removed: BTreeMap<(u32, u32), u32>,
    #[serde(skip)]
    transitions: Vec<Transition>,
    #[serde(skip)]
    hits: Vec<Sweep>,
    #[serde(skip)]
    translations: BTreeMap<u32, (u32, Vector<Real>)>,
    #[serde(skip)]
    contacts: Vec<colliders::PointSample>,
    #[serde(skip)]
    graph: Vec<contact_graph::Edge>,
    #[serde(skip)]
    ray_token: u64,
    #[serde(skip)]
    lines: Vec<debug::Line>,
    #[serde(skip)]
    candidates: Vec<ColliderHandle>,
    #[cfg(test)]
    #[serde(skip)]
    brute_force: bool,
    #[serde(skip)]
    motion: capsule::Motion,
    #[serde(skip)]
    blend: Isometry<Real>,
    multibody: MultibodyJointSet,
    ccd: CCDSolver,
    #[serde(skip)]
    query: QueryPipeline,
    #[serde(skip)]
    normal: Vector<Real>,
    #[serde(skip)]
    dirty: bool,
    ids: BTreeMap<u32, (RigidBodyHandle, ColliderHandle)>,
}

// Thread-affine storage. Never recycle ids, even after removal or thread exit.
thread_local! {
    static WORLDS: RefCell<BTreeMap<u32, World>> = RefCell::default();
}
fn id() -> Option<u32> {
    static NEXT: AtomicU32 = AtomicU32::new(1);
    NEXT.fetch_update(Ordering::Relaxed, Ordering::Relaxed, |n| n.checked_add(1))
        .ok()
}
fn with<T: Default>(w: u32, f: impl FnOnce(&mut World) -> Option<T>) -> T {
    WORLDS.with(|all| all.borrow_mut().get_mut(&w).and_then(f).unwrap_or_default())
}

fn bounded(values: &[f32]) -> bool {
    values.iter().all(|v| v.abs() <= 1.0e6)
}

#[no_mangle]
pub extern "C" fn bsp_world(x: f32, y: f32, z: f32) -> u32 {
    if !bounded(&[x, y, z]) {
        return 0;
    }
    let Some(w) = id() else { return 0 };
    WORLDS.with(|all| {
        all.borrow_mut().insert(
            w,
            World {
                gravity: vector![x, y, z],
                ..Default::default()
            },
        )
    });
    w
}

#[no_mangle]
pub extern "C" fn bsp_close(w: u32) -> u32 {
    WORLDS.with(|all| all.borrow_mut().remove(&w).is_some() as u32)
}

#[no_mangle]
pub extern "C" fn bsp_add(
    w: u32,
    kind: u32,
    shape: u32,
    x: f32,
    y: f32,
    z: f32,
    a: f32,
    b: f32,
    c: f32,
    sensor: u32,
    ccd: u32,
    membership: u32,
    mask: u32,
) -> u32 {
    bsp_insert(
        w, kind, shape, x, y, z, a, b, c, sensor, ccd, membership, mask, 0, 0, 0.5, 0., 1., 0,
    )
}

#[no_mangle]
pub extern "C" fn bsp_insert(
    w: u32,
    kind: u32,
    shape: u32,
    x: f32,
    y: f32,
    z: f32,
    a: f32,
    b: f32,
    c: f32,
    sensor: u32,
    ccd: u32,
    membership: u32,
    mask: u32,
    rows: u32,
    cols: u32,
    friction: f32,
    restitution: f32,
    amount: f32,
    fixed_mass: u32,
) -> u32 {
    with(w, |s| {
        let data = std::mem::take(&mut s.geometry);
        if !bounded(&[x, y, z, a, b, c])
            || !(0.0..=100.).contains(&friction)
            || !(0.0..=1.).contains(&restitution)
            || !(1e-6..=1e6).contains(&amount)
        {
            return None;
        }
        let builder = match kind {
            0 => RigidBodyBuilder::fixed(),
            1 => RigidBodyBuilder::dynamic(),
            2 => RigidBodyBuilder::kinematic_velocity_based(),
            3 => RigidBodyBuilder::kinematic_position_based(),
            _ => return None,
        };
        let collider = data
            .resolve(s, shape, kind, a, b, c, rows, cols)?
            .friction(friction)
            .restitution(restitution);
        let mass =
            compound::Update::new(&*collider.shape, compound::Policy::new(amount, fixed_mass))?;
        let collider = if fixed_mass == 0 {
            collider.density(amount)
        } else {
            collider.mass(amount)
        };
        let key = id()?;
        let h = s.bodies.insert(
            builder
                .translation(vector![x, y, z])
                .ccd_enabled(ccd != 0)
                .build(),
        );
        let groups = InteractionGroups::new(
            Group::from_bits_retain(membership),
            Group::from_bits_retain(mask),
        );
        let co = s.shapes.insert_with_parent(
            collider
                .user_data(key.into())
                .sensor(sensor != 0)
                .active_events(ActiveEvents::COLLISION_EVENTS)
                .collision_groups(groups)
                .build(),
            h,
            &mut s.bodies,
        );
        if s.shapes[co].shape().as_compound().is_some() {
            mass.apply(s, co);
            s.bodies[h].recompute_mass_properties_from_colliders(&s.shapes);
        }
        s.ids.insert(key, (h, co));
        s.dirty = true;
        Some(key)
    })
}

// All handles are checked before the first mutation. Removing a body
// never removes a different body, even when they share joints.
fn remove_live(s: &mut World, key: u32, batch: bool) {
    let (h, _) = s.ids.remove(&key).expect("validated live body");
    s.targets.remove(&key);
    // Rapier reports stopped pairs on the following simulation step.
    for collider in s.bodies[h].colliders() {
        s.removed.insert(collider.into_raw_parts(), key);
        if !batch {
            s.rules.forget(*collider);
        }
        s.revisions.remove(&colliders::token(*collider));
        s.refresh.remove(&collider.into_raw_parts());
        s.compound_mass.remove(&collider.into_raw_parts());
    }
    s.bodies.remove(
        h,
        &mut s.islands,
        &mut s.shapes,
        &mut s.joints,
        &mut s.multibody,
        true,
    );
}

fn finish_removal(s: &mut World) {
    s.links.retain(|_, handle| s.joints.get(*handle).is_some());
    s.dirty = true;
}

#[no_mangle]
pub extern "C" fn bsp_remove(w: u32, key: u32) -> u32 {
    with(w, |s| {
        s.ids.get(&key)?;
        remove_live(s, key, false);
        finish_removal(s);
        Some(1)
    })
}

#[no_mangle]
pub extern "C" fn bsp_remove8(
    w: u32,
    total: u32,
    offset: u32,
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
        let (count, queue) = &mut s.removals;
        if offset == 0 {
            queue.clear();
            *count = total;
        }
        if total > 4096 || *count != total || offset as usize != queue.len() || offset >= total {
            queue.clear();
            return None;
        }
        let packet = [a, b, c, d, e, f, g, h];
        queue.extend_from_slice(&packet[..(total - offset).min(8) as usize]);
        if queue.len() != total as usize {
            return Some(1);
        }
        let keys = std::mem::take(queue);
        let mut seen = std::collections::BTreeSet::new();
        for key in &keys {
            if !s.ids.contains_key(key) || !seen.insert(*key) {
                return None;
            }
        }
        for key in keys {
            remove_live(s, key, true);
        }
        s.rules.retain_live(&s.shapes);
        finish_removal(s);
        Some(1)
    })
}

#[no_mangle]
pub extern "C" fn bsp_step(w: u32, seconds: f32, count: u32) -> u32 {
    with(w, |s| {
        if !(1..=256).contains(&count) {
            return None;
        }
        let dt = seconds / count as f32;
        if !(1e-6..=1.).contains(&dt) {
            return None;
        }
        let params = s.settings.params(dt);
        s.frame = s.frame.checked_add(1)?;
        s.transitions.clear();
        let mut events = Events::default();
        let mut refreshed = geometry::refresh_contacts(s, &mut events);
        for substep in 0..count {
            for (h, from, to) in s.targets.values() {
                let pose = if substep + 1 == count {
                    *to
                } else {
                    from.lerp_slerp(to, (substep + 1) as f32 / count as f32)
                };
                s.bodies[*h].set_next_kinematic_position(pose);
            }
            s.pipeline.step(
                &s.gravity,
                &params,
                &mut s.islands,
                &mut s.broad,
                &mut s.narrow,
                &mut s.bodies,
                &mut s.shapes,
                &mut s.joints,
                &mut s.multibody,
                &mut s.ccd,
                None,
                &s.rules,
                &events,
            );
            if substep == 0 {
                events.reconcile(&mut refreshed);
            }
            events.save(s, substep);
            s.removed.clear();
        }
        s.targets.clear();
        s.dirty = true;
        Some(1)
    })
}

#[no_mangle]
pub extern "C" fn bsp_pair(w: u32, a: u32, b: u32) -> u32 {
    with(w, |s| {
        let mut sensor = false;
        for &left in s.bodies[s.ids.get(&a)?.0].colliders() {
            for &right in s.bodies[s.ids.get(&b)?.0].colliders() {
                if s.narrow
                    .contact_pair(left, right)
                    .is_some_and(|p| p.has_any_active_contact)
                {
                    return Some(2);
                }
                sensor |= s.narrow.intersection_pair(left, right) == Some(true);
            }
        }
        if sensor {
            return Some(3);
        }
        Some(1)
    })
}

#[no_mangle]
pub extern "C" fn bsp_velocity(w: u32, key: u32, x: f32, y: f32, z: f32) -> u32 {
    with(w, |s| {
        let body = &mut s.bodies[s.ids.get(&key)?.0];
        if body.body_type() == RigidBodyType::KinematicPositionBased
            || body.is_fixed()
            || !bounded(&[x, y, z])
        {
            return None;
        }
        body.set_linvel(vector![x, y, z], true);
        Some(1)
    })
}

#[no_mangle]
pub extern "C" fn bsp_component(w: u32, key: u32, axis: u32) -> f32 {
    WORLDS.with(|all| {
        let all = all.borrow();
        let Some(s) = all.get(&w) else {
            return f32::NAN;
        };
        let Some(&(h, _)) = s.ids.get(&key) else {
            return f32::NAN;
        };
        let body = &s.bodies[h];
        match axis {
            0..=2 => body.translation()[axis as usize],
            3..=5 => body.linvel()[(axis - 3) as usize],
            6..=9 => body.rotation().coords[(axis - 6) as usize],
            10 => body.mass(),
            11..=13 => body.angvel()[(axis - 11) as usize],
            14..=16 => body.mass_properties().local_mprops.local_com[(axis - 14) as usize],
            17..=19 => {
                body.mass_properties().local_mprops.principal_inertia()[(axis - 17) as usize]
            }
            20..=23 => {
                body.mass_properties()
                    .local_mprops
                    .principal_inertia_local_frame
                    .coords[(axis - 20) as usize]
            }
            24..=26 if body.is_dynamic() => body.user_force()[(axis - 24) as usize],
            27..=29 if body.is_dynamic() => body.user_torque()[(axis - 27) as usize],
            30 if body.is_dynamic() => body.linear_damping(),
            31 if body.is_dynamic() => body.angular_damping(),
            32 if body.is_dynamic() => body.gravity_scale(),
            33..=35 => body.center_of_mass()[(axis - 33) as usize],
            _ => f32::NAN,
        }
    })
}

#[no_mangle]
pub extern "C" fn bsp_ray(
    w: u32,
    x: f32,
    y: f32,
    z: f32,
    dx: f32,
    dy: f32,
    dz: f32,
    max: f32,
    mask: u32,
) -> u64 {
    bsp_filtered_ray(w, x, y, z, dx, dy, dz, max, mask, u32::MAX, 1, 0)
}

#[no_mangle]
pub extern "C" fn bsp_normal(w: u32, i: u32) -> f32 {
    with(w, |s| s.normal.as_slice().get(i as usize).copied())
}

#[no_mangle]
pub extern "C" fn bsp_filtered_ray(
    w: u32,
    x: f32,
    y: f32,
    z: f32,
    dx: f32,
    dy: f32,
    dz: f32,
    max: f32,
    mask: u32,
    membership: u32,
    sensors: u32,
    exclude: u32,
) -> u64 {
    with(w, |s| {
        if !bounded(&[x, y, z, dx, dy, dz, max]) || max < 0. {
            return None;
        }
        let ray = Ray::new(point![x, y, z], vector![dx, dy, dz].try_normalize(1e-8)?);
        if s.dirty {
            s.query.update(&s.shapes);
            s.dirty = false;
        }
        let mut filter = QueryFilter::default().groups(InteractionGroups::new(
            Group::from_bits_retain(membership),
            Group::from_bits_retain(mask),
        ));
        if sensors == 0 {
            filter = filter.exclude_sensors();
        }
        if exclude != 0 {
            filter = filter.exclude_rigid_body(s.ids.get(&exclude)?.0);
        }
        let (h, hit) = s
            .query
            .cast_ray_and_get_normal(&s.bodies, &s.shapes, &ray, max, true, filter)?;
        s.ray_token = colliders::token(h);
        s.normal = hit.normal;
        let t = hit.time_of_impact;
        Some(((s.shapes[h].user_data as u64) << 32) | u64::from(t.to_bits()))
    })
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::time::Instant;

    // Two independent simulations. Compare every output bit of the public motion
    // state, even after bodies sleep. Periodically re-energize the pile.
    #[test]
    fn physics50() {
        fn fixture() -> (u32, Vec<u32>) {
            let w = bsp_world(0., -9.81, 0.);
            assert_ne!(
                bsp_add(w, 0, 1, 0., -0.5, 0., 100., 0.5, 100., 0, 0, 1, 1),
                0
            );
            let ids = (0..50)
                .map(|i| {
                    let h = bsp_add(
                        w,
                        1,
                        1,
                        (i % 10) as f32 * 1.2,
                        1. + (i / 10) as f32 * 1.1,
                        0.,
                        0.5,
                        0.5,
                        0.5,
                        0,
                        0,
                        1,
                        1,
                    );
                    assert_ne!(h, 0);
                    h
                })
                .collect();
            (w, ids)
        }
        let (a, left) = fixture();
        let (b, right) = fixture();
        let mut times = Vec::new();
        for i in 0..10000 {
            if i % 100 == 0 {
                let index = (i / 100) % 50;
                assert_eq!(bsp_velocity(a, left[index], 0., 4., 0.), 1);
                assert_eq!(bsp_velocity(b, right[index], 0., 4., 0.), 1);
            }
            let start = Instant::now();
            assert_eq!(bsp_step(a, 1. / 60., 1), 1);
            times.push(start.elapsed().as_nanos());
            assert_eq!(bsp_step(b, 1. / 60., 1), 1);
            for (&l, &r) in left.iter().zip(&right) {
                for axis in 0..10 {
                    let value = bsp_component(a, l, axis);
                    assert!(value.is_finite());
                    assert_eq!(value.to_bits(), bsp_component(b, r, axis).to_bits());
                }
            }
        }
        times.sort_unstable();
        println!(
            "physics50 step ns p50={} p95={} p99={}",
            times[4999], times[9499], times[9899]
        );
        assert_eq!(bsp_close(a), 1);
        assert_eq!(bsp_close(b), 1);
    }
}
