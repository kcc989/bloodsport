//! Per-world staging for geometry copied through the scalar WASM/native ABI.
use super::{bounded, with};
use rapier3d::{na::DMatrix, parry::transformation::try_convex_hull, prelude::*};

#[derive(Default)]
pub(super) struct Geometry {
    points: Vec<Point<Real>>,
    triangles: Vec<[u32; 3]>,
    heights: Vec<Real>,
    parts: Vec<(Isometry<Real>, SharedShape)>,
}

const MAX: usize = 1 << 20;
fn length(v: f32) -> bool {
    (0.001..=10000.).contains(&v)
}

#[no_mangle]
pub extern "C" fn bsp_geometry(
    w: u32,
    op: u32,
    x: f32,
    y: f32,
    z: f32,
    a: f32,
    b: f32,
    c: f32,
) -> u32 {
    with(w, |s| {
        let g = &mut s.geometry;
        if !bounded(&[x, y, z, a, b, c]) {
            return None;
        }
        match op {
            0 => *g = Geometry::default(),
            1 if g.points.len() < MAX => g.points.push(point![x, y, z]),
            2 if g.heights.len() < MAX => g.heights.push(x),
            3..=4 if g.parts.len() < 1024 && length(a) => {
                let shape = match op {
                    3 => SharedShape::ball(a),
                    4 if length(b) && length(c) => SharedShape::cuboid(a, b, c),
                    _ => return None,
                };
                g.parts.push((Isometry::translation(x, y, z), shape))
            }
            _ => return None,
        }
        Some(1)
    })
}

#[no_mangle]
pub extern "C" fn bsp_triangle(w: u32, a: u32, b: u32, c: u32) -> u32 {
    with(w, |s| {
        let g = &mut s.geometry;
        if g.triangles.len() >= MAX {
            return None;
        }
        let p = g.points.get(a as usize)?;
        let u = g.points.get(b as usize)? - p;
        let v = g.points.get(c as usize)? - p;
        if u.cross(&v).norm_squared() < 1e-16 {
            return None;
        }
        g.triangles.push([a, b, c]);
        Some(1)
    })
}

impl Geometry {
    pub(super) fn build(
        self,
        shape: u32,
        kind: u32,
        a: f32,
        b: f32,
        c: f32,
        rows: u32,
        cols: u32,
    ) -> Option<ColliderBuilder> {
        match shape {
            0 if length(a) => Some(ColliderBuilder::ball(a)),
            1 if length(a) && length(b) && length(c) => Some(ColliderBuilder::cuboid(a, b, c)),
            2 if length(a) && length(b) => Some(ColliderBuilder::capsule_y(b, a)),
            3 if (4..=4096).contains(&self.points.len()) => {
                let (vertices, triangles) = try_convex_hull(&self.points).ok()?;
                if vertices.len() < 4 || triangles.len() < 4 {
                    return None;
                }
                let hull = SharedShape::convex_mesh(vertices, &triangles)?;
                if hull.mass_properties(1.).mass() <= 1e-9 {
                    return None;
                }
                Some(ColliderBuilder::new(hull))
            }
            4 if kind == 0 && !self.triangles.is_empty() => {
                Some(ColliderBuilder::trimesh(self.points, self.triangles))
            }
            5 if kind == 0
                && rows >= 2
                && cols >= 2
                && length(a)
                && length(b)
                && length(c)
                && rows.checked_mul(cols)? as usize == self.heights.len() =>
            {
                let matrix = DMatrix::from_row_slice(rows as usize, cols as usize, &self.heights);
                Some(ColliderBuilder::heightfield(matrix, vector![a, b, c]))
            }
            6 if !self.parts.is_empty() => Some(ColliderBuilder::compound(self.parts)),
            _ => None,
        }
    }
}

#[no_mangle]
pub extern "C" fn bsp_part(
    w: u32,
    kind: u32,
    x: f32,
    y: f32,
    z: f32,
    a: f32,
    b: f32,
    c: f32,
    qx: f32,
    qy: f32,
    qz: f32,
    qw: f32,
) -> u32 {
    with(w, |s| {
        if !bounded(&[x, y, z, a, b, c, qx, qy, qz, qw])
            || !length(a)
            || !length(b)
            || s.geometry.parts.len() >= 1024
        {
            return None;
        }
        let shape = match kind {
            0 if length(c) => SharedShape::cuboid(a, b, c),
            1 => SharedShape::capsule_y(b, a),
            _ => return None,
        };
        let rotation = rapier3d::na::UnitQuaternion::try_new(
            rapier3d::na::Quaternion::new(qw, qx, qy, qz),
            1e-8,
        )?;
        s.geometry.parts.push((
            Isometry::from_parts(vector![x, y, z].into(), rotation),
            shape,
        ));
        Some(1)
    })
}

pub(super) struct Stored {
    shape: SharedShape,
    terrain: bool,
}

impl Geometry {
    pub(super) fn resolve(
        self,
        s: &super::World,
        shape: u32,
        kind: u32,
        a: f32,
        b: f32,
        c: f32,
        rows: u32,
        cols: u32,
    ) -> Option<ColliderBuilder> {
        if shape != 7 {
            return self.build(shape, kind, a, b, c, rows, cols);
        }
        let resource = s.resources.get(&rows)?;
        if resource.terrain && kind != 0 {
            return None;
        }
        Some(ColliderBuilder::new(resource.shape.clone()))
    }
}

#[no_mangle]
pub extern "C" fn bsp_store_shape(
    w: u32,
    shape: u32,
    a: f32,
    b: f32,
    c: f32,
    rows: u32,
    cols: u32,
) -> u32 {
    with(w, |s| {
        let stage = std::mem::take(&mut s.geometry);
        if s.resources.len() >= 4096 || !bounded(&[a, b, c]) {
            return None;
        }
        let co = stage.build(shape, 0, a, b, c, rows, cols)?.build();
        let id = super::id()?;
        s.resources.insert(
            id,
            Stored {
                shape: co.shared_shape().clone(),
                terrain: matches!(shape, 4 | 5),
            },
        );
        Some(id)
    })
}
#[no_mangle]
pub extern "C" fn bsp_resource(w: u32, key: u32, op: u32) -> u32 {
    with(w, |s| match op {
        0 => Some(s.resources.len() as u32 + 1),
        1 => s.resources.remove(&key).map(|_| 1),
        2..=7 => {
            let bounds = s.resources.get(&key)?.shape.compute_local_aabb();
            Some(
                if op < 5 {
                    bounds.mins[(op - 2) as usize]
                } else {
                    bounds.maxs[(op - 5) as usize]
                }
                .to_bits(),
            )
        }
        8 => s.resources.get(&key).map(|_| 1),
        9 => {
            let shape = s.resources.get(&key)?.shape.clone();
            super::prepared::retain_hull(s, shape)
        }
        10 => Some(s.hulls.len() as u32 + 1),
        _ => None,
    })
}

#[cfg(test)]
#[test]
fn store_capacity_and_shared_allocation_lifetime() {
    use super::{bsp_close, bsp_remove, bsp_world};
    let w = bsp_world(0., 0., 0.);
    let store = || bsp_store_shape(w, 0, 0.3, 0., 0., 0, 0);
    let key = store();
    for _ in 1..4096 {
        assert_ne!(store(), 0);
    }
    assert_eq!(store(), 0);
    let spawn = |x| {
        super::bsp_insert(
            w, 1, 7, x, 0., 0., 0., 0., 0., 0, 0, 1, 1, key, 0, 0.5, 0., 1., 0,
        )
    };
    let a = spawn(0.);
    let b = spawn(2.);
    assert_ne!(a, 0);
    assert_ne!(b, 0);
    with(w, |s| {
        let handle = |id| s.ids[&id].1;
        let sa = s.shapes[handle(a)].shape();
        let sb = s.shapes[handle(b)].shape();
        assert!(std::ptr::eq(sa, sb));
        Some(())
    });
    assert_eq!(bsp_resource(w, key, 1), 1);
    assert_eq!(spawn(3.), 0);
    assert_ne!(store(), 0);
    assert_eq!(bsp_remove(w, a), 1);
    assert_eq!(bsp_remove(w, b), 1);
    assert_eq!(bsp_close(w), 1);
}

#[no_mangle]
pub extern "C" fn bsp_replace_shape(w: u32, key: u32, token: u64, resource: u32) -> u32 {
    with(w, |s| replace(s, key, token, resource))
}

pub(super) fn replacement(
    s: &super::World,
    key: u32,
    token: u64,
    resource: u32,
) -> Option<(ColliderHandle, &SharedShape, u64)> {
    let h = s.resolve(key, token)?;
    let stored = s.resources.get(&resource)?;
    if stored.terrain && !s.bodies[s.ids[&key].0].is_fixed() {
        return None;
    }
    Some((
        h,
        &stored.shape,
        s.revisions.get(&token).copied().unwrap_or(1),
    ))
}

pub(super) fn replace(s: &mut super::World, key: u32, token: u64, resource: u32) -> Option<u32> {
    let (h, shape, version) = replacement(s, key, token, resource)?;
    let next = version.checked_add(1)?;
    let parent = s.ids[&key].0;
    let last = *s.bodies[parent].colliders().last()?;
    let old = s.shapes[h].shape();
    let local = s.shapes[h].position_wrt_parent()?;
    let reach = |shape: &dyn Shape| {
        let sphere = shape.compute_bounding_sphere(local);
        sphere.center.coords.norm() + sphere.radius
    };
    let refresh = !s.bodies[parent].is_fixed()
        && (shape.ccd_thickness() < old.ccd_thickness() || reach(&**shape) > reach(old));
    let mass = super::compound::Update::replacement(s, h, &**shape)?;
    let shape = shape.clone();
    if s.narrow
        .contact_pairs_with(h)
        .any(|p| !p.manifolds.is_empty())
    {
        s.refresh.insert(h.into_raw_parts());
    }
    s.shapes[h].set_shape(shape);
    if let Some(update) = mass {
        update.apply(s, h);
    }
    // Rapier 0.22 caches CCD thickness and angular reach on attachment only.
    // Reattach without removing the collider from its arena. Moving directly
    // between parents preserves its local pose (detaching to None loses it).
    // Its cached min thickness and max reach remain conservative otherwise.
    if refresh {
        let staging = s.bodies.insert(RigidBodyBuilder::fixed());
        s.shapes.set_parent(h, Some(staging), &mut s.bodies);
        s.shapes.set_parent(h, Some(parent), &mut s.bodies);
        // RigidBody::remove_collider_internal uses swap_remove. Undo its
        // permutation to preserve every ordinal, including primary slot 0.
        if last != h {
            s.shapes.set_parent(last, Some(staging), &mut s.bodies);
            s.shapes.set_parent(last, Some(parent), &mut s.bodies);
        }
        s.bodies.remove(
            staging,
            &mut s.islands,
            &mut s.shapes,
            &mut s.joints,
            &mut s.multibody,
            false,
        );
    }
    s.bodies[parent].recompute_mass_properties_from_colliders(&s.shapes);
    s.bodies[parent].wake_up(true);
    s.dirty = true;
    s.revisions.insert(token, next);
    Some(1)
}

// Parry 0.17.6 can reuse old local contacts after a shape edit, even when
// Rapier invalidates the workspace. Rapier 0.22 exposes no mutable pair.
// Move just these pairs out of the solid graph and back via its public
// change handler. No solve, query or application callback sees the transfer.
pub(super) fn refresh_contacts(s: &mut super::World, events: &mut super::Events) -> super::Events {
    let stale = super::Events::default();
    if s.refresh.is_empty() {
        return stale;
    }
    // Clear detached graph nodes before Rapier visits their neighbors.
    if !s.removed.is_empty() {
        let removed: Vec<_> = s
            .removed
            .keys()
            .map(|&(i, g)| ColliderHandle::from_raw_parts(i, g))
            .collect();
        s.narrow.handle_user_changes(
            Some(&mut s.islands),
            &[],
            &removed,
            &mut s.shapes,
            &mut s.bodies,
            events,
        );
    }
    for (i, g) in std::mem::take(&mut s.refresh) {
        let h = ColliderHandle::from_raw_parts(i, g);
        for sensor in [true, false] {
            s.shapes[h].set_sensor(sensor);
            s.narrow.handle_user_changes(
                Some(&mut s.islands),
                &[h],
                &[],
                &mut s.shapes,
                &mut s.bodies,
                &stale,
            );
        }
    }
    stale
}

// Retain immutable parts only. Parry rejects nested composite shapes.
#[no_mangle]
pub extern "C" fn bsp_resource_part(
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
        if !bounded(&[x, y, z, qx, qy, qz, qw]) || s.geometry.parts.len() >= 1024 {
            return None;
        }
        let shape = &s.resources.get(&key)?.shape;
        shape.as_support_map()?;
        if shape.as_composite_shape().is_some() {
            return None;
        }
        let q = rapier3d::na::UnitQuaternion::try_new(
            rapier3d::na::Quaternion::new(qw, qx, qy, qz),
            1e-8,
        )?;
        s.geometry.parts.push((
            Isometry::from_parts(vector![x, y, z].into(), q),
            shape.clone(),
        ));
        Some(1)
    })
}

pub(super) fn compound(s: &super::World, key: u32) -> Option<SharedShape> {
    let shape = &s.resources.get(&key)?.shape;
    shape.as_compound()?;
    Some(shape.clone())
}
