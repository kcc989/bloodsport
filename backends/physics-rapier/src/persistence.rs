//! Trusted local saves. CRC guards against accidental damage, not forgery.
use super::{checkpoint::VERSION, id, with, World, WORLDS};
use bincode::Options;
use std::cell::RefCell;

const MAGIC: &[u8] = b"BSPORT\0rapier3d/0.22.0+enhanced-determinism\0";
const DISK_VERSION: u32 = 0x0016_0002;
const WITH_RULES: u32 = 0x0016_0003;
const WITH_REFRESH: u32 = 0x0016_0004;
const LIMIT: usize = 16 * 1024 * 1024;
const HEADER: usize = MAGIC.len() + 16;
thread_local! { static DATA:RefCell<Vec<u8>>=const {RefCell::new(Vec::new())}; }

fn codec() -> impl Options {
    bincode::DefaultOptions::new()
        .with_little_endian()
        .with_fixint_encoding()
        .with_limit((LIMIT - HEADER) as u64)
        .reject_trailing_bytes()
}

fn target() -> u32 {
    if cfg!(target_arch = "wasm32") {
        1
    } else if cfg!(target_arch = "x86_64") {
        2
    } else if cfg!(target_arch = "aarch64") {
        3
    } else {
        0
    }
}

fn encode(s: &World) -> Option<Vec<u8>> {
    if target() == 0 {
        return None;
    }
    let mut bytes = MAGIC.to_vec();
    let version = if !s.refresh.is_empty() {
        WITH_REFRESH
    } else if s.rules.empty() {
        DISK_VERSION
    } else {
        WITH_RULES
    };
    bytes.extend(version.to_le_bytes());
    bytes.extend(target().to_le_bytes());
    bytes.extend(0u32.to_le_bytes());
    if version == WITH_REFRESH {
        codec()
            .serialize_into(&mut bytes, &(s.settings, &s.rules, &s.refresh, s))
            .ok()?;
    } else if version == WITH_RULES {
        codec()
            .serialize_into(&mut bytes, &(s.settings, &s.rules, s))
            .ok()?;
    } else {
        codec().serialize_into(&mut bytes, &(s.settings, s)).ok()?;
    }
    let len = u32::try_from(bytes.len() + 4).ok()?;
    bytes[HEADER - 8..HEADER - 4].copy_from_slice(&len.to_le_bytes());
    bytes.extend(crc32fast::hash(&bytes).to_le_bytes());
    Some(bytes)
}

fn decode(bytes: &[u8]) -> Option<World> {
    if !(HEADER..=LIMIT).contains(&bytes.len()) || !bytes.starts_with(MAGIC) || target() == 0 {
        return None;
    }
    let word = |offset: usize| u32::from_le_bytes(bytes[offset..offset + 4].try_into().unwrap());
    let end = bytes.len() - 4;
    if word(MAGIC.len() + 4) != target()
        || word(MAGIC.len() + 8) as usize != bytes.len()
        || word(end) != crc32fast::hash(&bytes[..end])
    {
        return None;
    }
    let payload = &bytes[HEADER - 4..end];
    let mut s: World = match word(MAGIC.len()) {
        VERSION => codec().deserialize(payload).ok()?,
        WITH_REFRESH => {
            let (settings, rules, refresh, mut s): (
                super::mechanism::Settings,
                super::surface::Rules,
                std::collections::BTreeSet<(u32, u32)>,
                World,
            ) = codec().deserialize(payload).ok()?;
            if !settings.valid() || !rules.valid(&s.shapes) || refresh.is_empty() {
                return None;
            }
            for &(i, g) in &refresh {
                if s.shapes
                    .get(rapier3d::prelude::ColliderHandle::from_raw_parts(i, g))?
                    .is_sensor()
                {
                    return None;
                }
            }
            s.settings = settings;
            s.rules = rules;
            s.refresh = refresh;
            s
        }
        WITH_RULES => {
            let (settings, rules, mut s): (
                super::mechanism::Settings,
                super::surface::Rules,
                World,
            ) = codec().deserialize(payload).ok()?;
            if !settings.valid() || !rules.valid(&s.shapes) {
                return None;
            }
            s.settings = settings;
            s.rules = rules;
            s
        }
        DISK_VERSION => {
            let (settings, mut s): (super::mechanism::Settings, World) =
                codec().deserialize(payload).ok()?;
            if !settings.valid() {
                return None;
            }
            s.settings = settings;
            s
        }
        _ => return None,
    };
    if s.ids.len() != s.bodies.len()
        || s.ids.len() > s.shapes.len()
        || s.links.len() != s.joints.len()
    {
        return None;
    }
    for (&key, &(h, c)) in &s.ids {
        let co = s.shapes.get(c)?;
        if s.bodies.get(h)?.additional_solver_iterations() > 64
            || co.parent() != Some(h)
            || co.user_data != u128::from(key)
            || s.bodies.get(h)?.colliders().first() != Some(&c)
        {
            return None;
        }
    }
    for (h, co) in s.shapes.iter() {
        let key = u32::try_from(co.user_data).ok()?;
        let parent = s.ids.get(&key)?.0;
        if co.parent() != Some(parent) || !s.bodies[parent].colliders().contains(&h) {
            return None;
        }
    }
    for h in s.links.values() {
        s.joints.get(*h)?;
    }
    s.rekey()?;
    // Disk IDs belong to a different process. Never let them alias a local handle.
    s.previous.clear();
    s.dirty = true;
    Some(s)
}

// No pointers cross the two independent WASM memories. A synchronous copy
// uses a bounded scratch buffer shared by calls on this thread.
#[no_mangle]
pub extern "C" fn bsp_encode(w: u32) -> u32 {
    with(w, |s| {
        let bytes = encode(s)?;
        let len = bytes.len() as u32;
        DATA.with(|d| *d.borrow_mut() = bytes);
        Some(len)
    })
}

#[no_mangle]
pub extern "C" fn bsp_read_word(index: u32) -> u32 {
    DATA.with(|d| {
        let data = d.borrow();
        let Some(bytes) = data.get(index as usize..) else {
            return 0;
        };
        let n = bytes.len().min(4);
        let mut word = [0u8; 4];
        word[..n].copy_from_slice(&bytes[..n]);
        u32::from_le_bytes(word)
    })
}

#[no_mangle]
pub extern "C" fn bsp_begin_bytes(n: u32) -> u32 {
    DATA.with(|d| {
        let mut data = d.borrow_mut();
        data.clear();
        if !(HEADER..=LIMIT).contains(&(n as usize)) {
            return 0;
        }
        data.resize(n as usize, 0);
        1
    })
}

#[no_mangle]
pub extern "C" fn bsp_write_word(index: u32, word: u32) {
    DATA.with(|d| {
        let mut data = d.borrow_mut();
        if let Some(bytes) = data.get_mut(index as usize..) {
            let n = bytes.len().min(4);
            bytes[..n].copy_from_slice(&word.to_le_bytes()[..n]);
        }
    })
}

#[no_mangle]
pub extern "C" fn bsp_decode() -> u32 {
    DATA.with(|d| {
        let s = decode(&d.borrow())?;
        let w = id()?;
        WORLDS.with(|all| all.borrow_mut().insert(w, s));
        Some(w)
    })
    .unwrap_or(0)
}

#[no_mangle]
pub extern "C" fn bsp_at(w: u32, index: u32, joint: u32) -> u32 {
    with(w, |s| {
        if joint == 0 {
            s.ids.keys().nth(index as usize).copied()
        } else {
            s.links.keys().nth(index as usize).copied()
        }
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn rejects_incompatible_metadata_even_with_valid_crc() {
        let original = encode(&World::default()).unwrap();
        for offset in [0, MAGIC.len(), MAGIC.len() + 4, MAGIC.len() + 8] {
            let mut bytes = original.clone();
            bytes[offset] ^= 1;
            let end = bytes.len() - 4;
            let crc = crc32fast::hash(&bytes[..end]);
            bytes[end..].copy_from_slice(&crc.to_le_bytes());
            assert!(decode(&bytes).is_none());
        }
    }
}

#[cfg(test)]
#[test]
fn schema_one_reads_with_original_defaults() {
    let mut bytes = MAGIC.to_vec();
    bytes.extend(VERSION.to_le_bytes());
    bytes.extend(target().to_le_bytes());
    bytes.extend(0u32.to_le_bytes());
    codec()
        .serialize_into(&mut bytes, &World::default())
        .unwrap();
    let n = (bytes.len() + 4) as u32;
    bytes[HEADER - 8..HEADER - 4].copy_from_slice(&n.to_le_bytes());
    bytes.extend(crc32fast::hash(&bytes).to_le_bytes());
    let params = decode(&bytes).unwrap().settings.params(0.01);
    assert_eq!(params.num_solver_iterations.get(), 4);
    assert_eq!(params.max_ccd_substeps, 1);
}

#[cfg(test)]
#[test]
fn boundary_lengths_and_invalid_staging() {
    assert_eq!(bsp_begin_bytes(HEADER as u32 - 1), 0);
    assert_eq!(bsp_begin_bytes(LIMIT as u32), 1);
    bsp_write_word(LIMIT as u32 - 1, 0xaabbccdd);
    assert_eq!(bsp_read_word(LIMIT as u32 - 1), 0xdd);
    bsp_write_word(u32::MAX, 123);
    assert_eq!(bsp_read_word(u32::MAX), 0);
    assert_eq!(bsp_decode(), 0);
    for n in [0, LIMIT as u32 + 1, u32::MAX] {
        assert_eq!(bsp_begin_bytes(n), 0);
        assert_eq!(bsp_decode(), 0);
    }
    // Exercise every truncation and every one-bit byte mutation of a real envelope.
    let data = encode(&World::default()).unwrap();
    for i in 0..data.len() {
        assert!(decode(&data[..i]).is_none());
        let mut damaged = data.clone();
        damaged[i] ^= 1;
        assert!(decode(&damaged).is_none());
    }
}
