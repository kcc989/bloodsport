//! Fixed-width packets avoid foreign memory access across two WASM instances.
use super::{bounded, bsp_filtered_ray, with};
use rapier3d::prelude::*;
// mode bit 0 selects linear velocity, bit 1 selects Z/Z instead of X/Y.
// A NaN sentinel distinguishes a stale key from a vector of all zeroes.
#[no_mangle]
pub extern "C" fn bsp_vectors(w: u32, a: u32, b: u32, mode: u32) -> u64 {
    with(w, |s| {
        let read = |key| {
            let body = s.bodies.get(s.ids.get(&key)?.0)?;
            Some(if mode & 1 == 0 {
                body.translation()
            } else {
                body.linvel()
            })
        };
        let first = read(a)?;
        let (lo, hi) = match mode {
            0 | 1 => (first.x, first.y),
            2 | 3 => (first.z, read(b)?.z),
            _ => return None,
        };
        Some(Some(
            u64::from(lo.to_bits()) | (u64::from(hi.to_bits()) << 32),
        ))
    })
    .unwrap_or(0x7fc000007fc00000)
}

#[no_mangle]
pub extern "C" fn bsp_commands4(
    w: u32,
    op: u32,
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
        let mut accepted = 0;
        for (i, (key, x, y, z)) in [
            (a, ax, ay, az),
            (b, bx, by, bz),
            (c, cx, cy, cz),
            (d, dx, dy, dz),
        ]
        .into_iter()
        .enumerate()
        {
            let Some(&(h, _)) = s.ids.get(&key) else {
                continue;
            };
            if !bounded(&[x, y, z]) {
                continue;
            }
            let rb = &mut s.bodies[h];
            let v = vector![x, y, z];
            match op {
                0 if rb.is_dynamic() || rb.body_type() == RigidBodyType::KinematicVelocityBased => {
                    rb.set_linvel(v, true)
                }
                1 if rb.is_dynamic() => rb.apply_impulse(v, true),
                2 if rb.is_dynamic() => rb.add_force(v, true),
                3 if rb.is_dynamic() => rb.apply_torque_impulse(v, true),
                4 if rb.is_dynamic() => rb.add_torque(v, true),
                _ => continue,
            }
            accepted |= 1 << i;
        }
        Some(accepted)
    })
}

#[no_mangle]
pub extern "C" fn bsp_rays2(
    w: u32,
    mask: u32,
    membership: u32,
    sensors: u32,
    exclude: u32,
    ax: f32,
    ay: f32,
    az: f32,
    adx: f32,
    ady: f32,
    adz: f32,
    al: f32,
    bx: f32,
    by: f32,
    bz: f32,
    bdx: f32,
    bdy: f32,
    bdz: f32,
    bl: f32,
) -> u64 {
    let first = bsp_filtered_ray(
        w, ax, ay, az, adx, ady, adz, al, mask, membership, sensors, exclude,
    );
    let second = bsp_filtered_ray(
        w, bx, by, bz, bdx, bdy, bdz, bl, mask, membership, sensors, exclude,
    );
    (first >> 32) | (second & 0xffffffff00000000)
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::{bsp_add, bsp_close, bsp_step, bsp_world};
    use std::time::Instant;
    #[test]
    fn packet_scene() {
        for count in [50usize, 500, 4096] {
            let world = bsp_world(0., -9.81, 0.);
            let ground = bsp_add(world, 0, 1, 60., -0.5, 60., 100., 0.5, 100., 0, 0, 1, 3);
            assert_ne!(ground, 0);
            let mut ids = Vec::new();
            for i in 0..count {
                let key = bsp_add(
                    world,
                    1,
                    0,
                    (i % 64) as f32 * 2.,
                    0.49,
                    (i / 64) as f32 * 2.,
                    0.5,
                    0.,
                    0.,
                    0,
                    0,
                    2,
                    3,
                );
                assert_ne!(key, 0);
                ids.push(key);
            }
            let mut times = Vec::new();
            for frame in 0..70 {
                let v = if frame % 2 == 0 { 0.01 } else { -0.01 };
                let start = Instant::now();
                for packet in ids.chunks(4) {
                    let mut p = [0; 4];
                    p[..packet.len()].copy_from_slice(packet);
                    assert_eq!(
                        bsp_commands4(
                            world, 1, p[0], v, 0., 0., p[1], v, 0., 0., p[2], v, 0., 0., p[3], v,
                            0., 0.
                        ),
                        (1 << packet.len()) - 1
                    );
                }
                assert_eq!(bsp_step(world, 1. / 60., 1), 1);
                for i in (0..count).step_by(2) {
                    let x = (i % 64) as f32 * 2.;
                    let z = (i / 64) as f32 * 2.;
                    let pair = bsp_rays2(
                        world,
                        2,
                        1,
                        0,
                        0,
                        x,
                        2.,
                        z,
                        0.,
                        -1.,
                        0.,
                        3.,
                        x + 2.,
                        2.,
                        z,
                        0.,
                        -1.,
                        0.,
                        3.,
                    );
                    assert_eq!(pair as u32, ids[i]);
                    assert_eq!((pair >> 32) as u32, ids[i + 1]);
                }
                if frame >= 10 {
                    times.push(start.elapsed().as_nanos());
                }
            }
            times.sort_unstable();
            println!(
                "dynamic={count} impulse + step + filtered rays p50={} p95={} ns",
                times[29], times[56]
            );
            assert_eq!(bsp_close(world), 1);
        }
    }
}
