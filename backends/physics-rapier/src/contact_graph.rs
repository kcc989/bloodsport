//! Read the solved narrow phase without walking the Cartesian product of bodies.
use super::{colliders::token, with};
use rapier3d::prelude::*;
use std::collections::BinaryHeap;

// Canonical token order matches Blood PairKey even after slots are recycled.
#[derive(Eq, Ord, PartialEq, PartialOrd)]
pub(super) struct Edge {
    low: u64,
    high: u64,
    owners: u64,
    data: u64,
}

#[no_mangle]
pub extern "C" fn bsp_contact_graph(
    w: u32,
    owner: u32,
    focus: u64,
    sensors: u32,
    limit: u32,
) -> u64 {
    with(w, |s| {
        s.graph.clear();
        if limit > 65536 {
            return None;
        }
        let target = match (owner, focus) {
            (0, 0) => None,
            _ => Some(s.resolve(owner, focus)?),
        };
        let mut total = 0u32;
        let mut heap = BinaryHeap::from(std::mem::take(&mut s.graph));
        let mut visit =
            |a: ColliderHandle, b: ColliderHandle, pair: Option<&ContactPair>| -> Option<()> {
                let (low, high) = if token(a) < token(b) { (a, b) } else { (b, a) };
                // Removed endpoints can linger in the graph until the next step.
                let (Some(left), Some(right)) = (s.shapes.get(low), s.shapes.get(high)) else {
                    return Some(());
                };
                total = total.checked_add(1)?;
                if limit == 0 {
                    return Some(());
                }
                let key = (token(low), token(high));
                if heap.len() == limit as usize {
                    let top: &Edge = heap.peek()?;
                    if key >= (top.low, top.high) {
                        return Some(());
                    }
                    heap.pop();
                }
                let data = if let Some(p) = pair {
                    let points = p
                        .manifolds
                        .iter()
                        .map(|m| m.data.solver_contacts.len())
                        .sum::<usize>();
                    let impulse = p.total_impulse_magnitude();
                    if points >= 1 << 31 || !impulse.is_finite() {
                        return None;
                    }
                    points as u64 | (u64::from(impulse.to_bits()) << 32)
                } else {
                    1 << 31
                };
                heap.push(Edge {
                    low: key.0,
                    high: key.1,
                    owners: left.user_data as u64 | ((right.user_data as u64) << 32),
                    data,
                });
                Some(())
            };
        let contacts = |p: &ContactPair| p.has_any_active_contact;
        if let Some(h) = target {
            for p in s.narrow.contact_pairs_with(h) {
                if contacts(p) {
                    visit(p.collider1, p.collider2, Some(p))?
                }
            }
            if sensors != 0 {
                for (a, b, active) in s.narrow.intersection_pairs_with(h) {
                    if active {
                        visit(a, b, None)?
                    }
                }
            }
        } else {
            for p in s.narrow.contact_pairs() {
                if contacts(p) {
                    visit(p.collider1, p.collider2, Some(p))?
                }
            }
            if sensors != 0 {
                for (a, b, active) in s.narrow.intersection_pairs() {
                    if active {
                        visit(a, b, None)?
                    }
                }
            }
        }
        s.graph = heap.into_sorted_vec();
        Some((u64::from(total) << 32) | (s.graph.len() as u64 + 1))
    })
}

#[no_mangle]
pub extern "C" fn bsp_contact_edge(w: u32, i: u32, field: u32) -> u64 {
    with(w, |s| {
        let edge = s.graph.get(i as usize)?;
        Some(match field {
            0 => edge.low,
            1 => edge.high,
            2 => edge.owners,
            3 => edge.data,
            _ => return None,
        })
    })
}
