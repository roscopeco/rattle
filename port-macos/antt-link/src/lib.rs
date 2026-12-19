//! What the compiler calls, for its executable to link.
mod shims;

#[global_allocator]
static ALLOCATOR: mimalloc::MiMalloc = mimalloc::MiMalloc;
