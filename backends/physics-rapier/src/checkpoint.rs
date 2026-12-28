//! In-process checkpoints and the pose/velocity part of portable recreation.
use super::{bounded, id, with, World, WORLDS};
use rapier3d::{
    na::{Quaternion, UnitQuaternion},
    prelude::*,
};
use std::{cell::RefCell, collections::BTreeMap};

// Rapier 0.22.0, enhanced determinism, Bloodsport checkpoint schema 1.
// Checkpoints never leave this thread or cross the native/WASM boundary.
pub(super) const VERSION: u32 = 0x0016_0001;
thread_local! {
    static SAVES:RefCell<BTreeMap<u32,World>>=RefCell::default();
}

impl World {
    fn saved(&self) -> Self {
        // PhysicsPipeline holds reusable scratch. Query acceleration, staging
        // and the previous call's output buffers are also reconstructed lazily.
        Self {
            gravity: self.gravity,
            settings: self.settings,
            rules: self.rules.clone(),
            refresh: self.refresh.clone(),
            compound_mass: self.compound_mass.clone(),
            islands: self.islands.clone(),
            broad: self.broad.clone(),
            narrow: self.narrow.clone(),
            bodies: self.bodies.clone(),
            shapes: self.shapes.clone(),
            joints: self.joints.clone(),
            links: self.links.clone(),
            removed: self.removed.clone(),
            multibody: self.multibody.clone(),
            ccd: self.ccd.clone(),
            ids: self.ids.clone(),
            dirty: true,
            ..Default::default()
        }
    }

    pub(super) fn rekey(&mut self) -> Option<()> {
        // Delayed end events may refer to an older, removed owner or a
        // detached child of a still-live body. Rekey each owner exactly once,
        // in creation order, before assigning IDs to surviving joints.
        for &key in self.ids.keys().chain(self.removed.values()) {
            self.previous.insert(key, 0);
        }
        for key in self.previous.values_mut() {
            *key = id()?;
        }
        for key in self.removed.values_mut() {
            *key = self.previous[key];
        }
        for (old, (body, shape)) in std::mem::take(&mut self.ids) {
            let new = self.previous[&old];
            for &h in self.bodies.get(body)?.colliders() {
                self.shapes.get_mut(h)?.user_data = new.into();
            }
            let rb = &self.bodies[body];
            if rb.body_type() == RigidBodyType::KinematicPositionBased
                && rb.position() != rb.next_position()
            {
                self.targets
                    .insert(new, (body, *rb.position(), *rb.next_position()));
            }
            self.ids.insert(new, (body, shape));
        }
        for (old, link) in std::mem::take(&mut self.links) {
            let new = id()?;
            self.links.insert(new, link);
            self.previous.insert(old, new);
        }
        Some(())
    }
}

#[no_mangle]
pub extern "C" fn bsp_save(w: u32, version: u32) -> u32 {
    if version != VERSION {
        return 0;
    }
    with(w, |s| {
        let key = id()?;
        SAVES.with(|all| all.borrow_mut().insert(key, s.saved()));
        Some(key)
    })
}

#[no_mangle]
pub extern "C" fn bsp_release(key: u32) -> u32 {
    SAVES.with(|all| all.borrow_mut().remove(&key).is_some() as u32)
}

#[no_mangle]
pub extern "C" fn bsp_restore(key: u32, version: u32) -> u32 {
    if version != VERSION {
        return 0;
    }
    SAVES
        .with(|all| {
            let mut s = all.borrow().get(&key)?.saved();
            s.rekey()?;
            let w = id()?;
            WORLDS.with(|worlds| worlds.borrow_mut().insert(w, s));
            Some(w)
        })
        .unwrap_or(0)
}

#[no_mangle]
pub extern "C" fn bsp_rebind(w: u32, old: u32) -> u32 {
    with(w, |s| {
        let new = *s.previous.get(&old)?;
        (s.ids.contains_key(&new) || s.links.contains_key(&new)).then_some(new)
    })
}

#[no_mangle]
pub extern "C" fn bsp_state(
    w: u32,
    key: u32,
    x: f32,
    y: f32,
    z: f32,
    qx: f32,
    qy: f32,
    qz: f32,
    qw: f32,
    vx: f32,
    vy: f32,
    vz: f32,
    wx: f32,
    wy: f32,
    wz: f32,
) -> u32 {
    with(w, |s| {
        if !bounded(&[x, y, z, qx, qy, qz, qw, vx, vy, vz, wx, wy, wz]) {
            return None;
        }
        let rotation = UnitQuaternion::try_new(Quaternion::new(qw, qx, qy, qz), 1e-8)?;
        let body = &mut s.bodies[s.ids.get(&key)?.0];
        if body.is_fixed() && [vx, vy, vz, wx, wy, wz].iter().any(|&n| n != 0.) {
            return None;
        }
        s.targets.remove(&key);
        body.set_position(
            Isometry::from_parts(vector![x, y, z].into(), rotation),
            true,
        );
        body.set_linvel(vector![vx, vy, vz], true);
        body.set_angvel(vector![wx, wy, wz], true);
        s.bodies
            .propagate_modified_body_positions_to_colliders(&mut s.shapes);
        s.dirty = true;
        Some(1)
    })
}

#[cfg(test)]
#[test]
fn repeated_create_restore_teardown() {
    use crate::{bsp_add, bsp_close, bsp_remove, bsp_step, bsp_world};
    let mut last = 0;
    for _ in 0..2048 {
        let w = bsp_world(0., -9.81, 0.);
        assert_ne!(w, 0);
        let b = bsp_add(w, 1, 0, 0., 1., 0., 0.5, 0., 0., 0, 0, 1, 1);
        assert_ne!(b, 0);
        assert_eq!(bsp_remove(w, last), 0);
        assert_eq!(bsp_step(w, f32::NAN, 1), 0);
        assert_eq!(bsp_step(w, 0.01, 1), 1);
        assert_eq!(bsp_save(w, VERSION + 1), 0);
        let save = bsp_save(w, VERSION);
        assert_ne!(save, 0);
        assert_eq!(bsp_close(w), 1);
        assert_eq!(bsp_close(w), 0);
        let copy = bsp_restore(save, VERSION);
        assert_ne!(copy, 0);
        assert_eq!(bsp_release(save), 1);
        assert_eq!(bsp_restore(save, VERSION), 0);
        assert_eq!(bsp_release(save), 0);
        assert_eq!(bsp_remove(copy, b), 0);
        last = bsp_rebind(copy, b);
        assert_ne!(last, 0);
        assert_eq!(bsp_remove(copy, last), 1);
        assert_eq!(bsp_close(copy), 1);
    }
    WORLDS.with(|all| assert!(all.borrow().is_empty()));
    SAVES.with(|all| assert!(all.borrow().is_empty()));
}
