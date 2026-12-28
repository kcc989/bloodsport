//! One borrowed host readback per world. Generational Rapier handles make
//! repeated reads independent of the number of unrelated bodies in the scene.
use super::{id, with};
use rapier3d::prelude::RigidBodyHandle;

#[derive(Default)]
pub(super) struct Gather {
    token: u32,
    slots: Vec<Option<RigidBodyHandle>>,
    pending: Vec<f32>,
    published: Vec<f32>,
    status: u32,
}

const OK: u32 = 1;
const SIZE: u32 = 2;
const SLOT: u32 = 3;
const BODY: u32 = 4;
const NONFINITE: u32 = 5;

#[no_mangle]
pub extern "C" fn bsp_gather_abi() -> u32 {
    1 << 16
}

#[no_mangle]
pub extern "C" fn bsp_gather_begin(w: u32, count: u32, width: u32) -> u32 {
    if !(1..=4096).contains(&count) || !matches!(width, 3 | 7 | 13) {
        return 0;
    }
    with(w, |s| {
        let token = id()?;
        let n = (count * width) as usize;
        s.gather = Gather {
            token,
            slots: vec![None; count as usize],
            pending: vec![0.; n],
            published: vec![0.; n],
            status: OK,
        };
        Some(token)
    })
}

#[no_mangle]
pub extern "C" fn bsp_gather_bind(w: u32, token: u32, slot: u32, body: u32) -> u32 {
    with(w, |s| {
        let g = &mut s.gather;
        if token == 0 || g.token != token {
            return None;
        }
        let Some(dest) = g.slots.get_mut(slot as usize) else {
            g.status = SLOT;
            return None;
        };
        // A bad rebind must not silently retain a previous body.
        *dest = s.ids.get(&body).map(|pair| pair.0);
        g.status = if dest.is_some() { OK } else { BODY };
        Some(dest.is_some() as u32)
    })
}

#[no_mangle]
pub extern "C" fn bsp_gather_read(w: u32, token: u32, count: u32, width: u32) -> *const f32 {
    with(w, |s| {
        let g = &mut s.gather;
        if token == 0 || g.token != token {
            return None;
        }
        if count as usize != g.slots.len()
            || !matches!(width, 3 | 7 | 13)
            || g.pending.len() != g.slots.len() * width as usize
        {
            g.status = SIZE;
            return None;
        }
        for (slot, row) in g
            .slots
            .iter()
            .zip(g.pending.chunks_exact_mut(width as usize))
        {
            let Some(body) = slot.and_then(|h| s.bodies.get(h)) else {
                g.status = BODY;
                return None;
            };
            row[..3].copy_from_slice(body.translation().as_slice());
            if width >= 7 {
                row[3..7].copy_from_slice(body.rotation().coords.as_slice());
            }
            if width == 13 {
                row[7..10].copy_from_slice(body.linvel().as_slice());
                row[10..13].copy_from_slice(body.angvel().as_slice());
            }
            if !row.iter().all(|v| v.is_finite()) {
                g.status = NONFINITE;
                return None;
            }
        }
        g.published.copy_from_slice(&g.pending);
        g.status = OK;
        Some(g.published.as_ptr())
    })
}

#[no_mangle]
pub extern "C" fn bsp_gather_status(w: u32, token: u32) -> u32 {
    with(w, |s| {
        (token != 0 && s.gather.token == token).then_some(s.gather.status)
    })
}

#[no_mangle]
pub extern "C" fn bsp_gather_release(w: u32, token: u32) -> u32 {
    with(w, |s| {
        if token == 0 || s.gather.token != token {
            return None;
        }
        s.gather = Gather::default();
        Some(1)
    })
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::{bsp_add, bsp_close, bsp_component, bsp_remove, bsp_step, bsp_world};

    fn add(w: u32, i: u32) -> u32 {
        let b = bsp_add(w, 1, 0, i as f32, 2., -1., 0.1, 0., 0., 0, 0, 1, 1);
        assert_ne!(b, 0);
        b
    }

    #[test]
    fn full_state_order() {
        let w = bsp_world(0., -10., 0.);
        let b = add(w, 1);
        assert_eq!(
            crate::checkpoint::bsp_state(
                w, b, 1., 2., 3., 1., 2., 3., 4., -1., 2., 3., 4., -5., 6.
            ),
            1
        );
        assert_eq!(bsp_step(w, 0.01, 1), 1);
        let token = bsp_gather_begin(w, 1, 13);
        assert_eq!(bsp_gather_bind(w, token, 0, b), 1);
        assert!(!bsp_gather_read(w, token, 1, 13).is_null());
        let row = with(w, |s| Some(s.gather.published.clone()));
        let expected =
            [0, 1, 2, 6, 7, 8, 9, 3, 4, 5, 11, 12, 13].map(|axis| bsp_component(w, b, axis));
        assert_eq!(row, expected);
        assert_eq!(bsp_close(w), 1);
    }

    #[test]
    fn ordered_atomic_readback() {
        let w = bsp_world(0., -10., 0.);
        let other = bsp_world(0., 0., 0.);
        let ids: Vec<_> = (0..50).rev().map(|i| add(w, i)).collect();
        let t = bsp_gather_begin(w, 50, 3);
        assert_ne!(t, 0);
        assert_eq!(bsp_gather_begin(w, 4097, 3), 0);
        assert_eq!(bsp_gather_begin(w, 0, 7), 0);
        assert!(bsp_gather_read(w, t, 50, 3).is_null());
        assert_eq!(bsp_gather_status(w, t), BODY);
        assert_eq!(bsp_gather_bind(w, t, 50, ids[0]), 0);
        assert_eq!(bsp_gather_status(w, t), SLOT);
        for (i, &b) in ids.iter().rev().enumerate() {
            assert_eq!(bsp_gather_bind(w, t, i as u32, b), 1);
        }
        assert!(bsp_gather_read(w, t, 49, 3).is_null());
        assert!(bsp_gather_read(w, t, 50, 7).is_null());
        assert_eq!(bsp_gather_status(w, t), SIZE);
        let p = bsp_gather_read(w, t, 50, 3);
        assert!(!p.is_null());
        let snapshot = with(w, |s| {
            assert_eq!(s.gather.published.as_ptr(), p);
            Some(s.gather.published.clone())
        });
        for (row, &b) in snapshot.chunks_exact(3).zip(ids.iter().rev()) {
            for axis in 0..3 {
                assert_eq!(row[axis], bsp_component(w, b, axis as u32));
            }
        }
        assert_eq!(bsp_step(w, 0.1, 1), 1);
        assert_eq!(bsp_remove(w, ids[0]), 1);
        let replacement = add(w, 100);
        assert!(bsp_gather_read(w, t, 50, 3).is_null());
        assert_eq!(bsp_gather_status(w, t), BODY);
        with(w, |s| {
            assert_eq!(snapshot, s.gather.published);
            Some(())
        });
        assert_eq!(bsp_gather_bind(w, t, 49, replacement), 1);
        assert_eq!(bsp_gather_read(w, t, 50, 3), p);
        assert_eq!(bsp_gather_bind(w, t, 49, add(other, 5)), 0);
        assert!(bsp_gather_read(w, t, 50, 3).is_null());
        let u = bsp_gather_begin(w, 4096, 7);
        assert_eq!(bsp_gather_status(w, t), 0);
        assert_eq!(bsp_gather_release(w, t), 0);
        for i in 0..4096 {
            assert_eq!(bsp_gather_bind(w, u, i, replacement), 1);
        }
        assert!(!bsp_gather_read(w, u, 4096, 7).is_null());
        with(w, |s| {
            assert!(s
                .gather
                .published
                .chunks_exact(7)
                .all(|r| r == [100., 2., -1., 0., 0., 0., 1.]));
            let h = s.ids[&replacement].0;
            let mut v = *s.bodies[h].translation();
            v.x = f32::NAN;
            s.bodies[h].set_translation(v, false);
            Some(())
        });
        assert!(bsp_gather_read(w, u, 4096, 7).is_null());
        assert_eq!(bsp_gather_status(w, u), NONFINITE);
        assert_eq!(bsp_gather_release(w, u), 1);
        assert_eq!(bsp_gather_release(w, u), 0);
        assert_eq!(bsp_close(other), 1);
        assert_eq!(bsp_close(w), 1);
        assert_eq!(bsp_gather_status(w, u), 0);
    }
}
