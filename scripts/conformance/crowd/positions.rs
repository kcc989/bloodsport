// Crossing-only experiment. Calls the installed solver through its public
// scalar API, in the same WASM instance. No access to the world internals.
use std::cell::RefCell;
const COUNT: usize = 50;

thread_local! {
    static IDS: RefCell<[u32; COUNT]> = const { RefCell::new([0; COUNT]) };
    static OUTPUT: RefCell<[[f32; 3]; COUNT]> = const { RefCell::new([[0.; 3]; COUNT]) };
}

#[no_mangle]
pub extern "C" fn crossing_abi() -> u32 {
    1 << 16
}

#[no_mangle]
pub extern "C" fn crossing_bind(slot: u32, body: u32) -> u32 {
    if slot as usize >= COUNT || body == 0 {
        return 0;
    }
    IDS.with(|ids| ids.borrow_mut()[slot as usize] = body);
    1
}

// Return a borrowed byte offset into this solver's memory. An invalid ID,
// world, length or nonfinite coordinate leaves the last output untouched.
#[no_mangle]
pub extern "C" fn crossing_positions(world: u32, count: u32) -> u32 {
    if count as usize != COUNT {
        return 0;
    }
    let mut pending = [[0.; 3]; COUNT];
    IDS.with(|ids| {
        for (xyz, &key) in pending.iter_mut().zip(ids.borrow().iter()) {
            for (axis, value) in xyz.iter_mut().enumerate() {
                *value = crate::bsp_component(world, key, axis as u32);
                if !value.is_finite() {
                    return 0;
                }
            }
        }
        OUTPUT.with(|output| {
            output.replace(pending);
            output.as_ptr() as u32
        })
    })
}
