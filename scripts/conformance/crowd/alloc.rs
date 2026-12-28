// Instrument only the benchmark's staged copy of the WASM solver.
use std::alloc::{GlobalAlloc, Layout, System};
use std::sync::atomic::{AtomicU32, Ordering::Relaxed};

struct Count;
static REQUESTS: AtomicU32 = AtomicU32::new(0);

#[global_allocator]
static ALLOCATOR: Count = Count;

// SAFETY: Every operation forwards the same pointer, size and layout to System.
// The counter is allocation-free, including during allocator initialization.
unsafe impl GlobalAlloc for Count {
    unsafe fn alloc(&self, layout: Layout) -> *mut u8 {
        REQUESTS.fetch_add(1, Relaxed);
        System.alloc(layout)
    }
    unsafe fn alloc_zeroed(&self, layout: Layout) -> *mut u8 {
        REQUESTS.fetch_add(1, Relaxed);
        System.alloc_zeroed(layout)
    }
    unsafe fn dealloc(&self, ptr: *mut u8, layout: Layout) {
        System.dealloc(ptr, layout);
    }
    unsafe fn realloc(&self, ptr: *mut u8, layout: Layout, size: usize) -> *mut u8 {
        REQUESTS.fetch_add(1, Relaxed);
        System.realloc(ptr, layout, size)
    }
}

#[no_mangle]
pub extern "C" fn crowd_requests() -> u32 {
    REQUESTS.load(Relaxed)
}
