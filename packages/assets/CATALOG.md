# Caller-driven asset loads

Import only `assets` for the catalog. It depends on the pinned Bloodshot
core and asks for no system capabilities. Each catalog has a fixed table of
up to 65,536 resources. Their slot indices are application IDs. Keep
paths, URLs, file descriptors and transport policy in the application.

1. Call `assets.catalog(resources, budget, chunk)` with byte lengths and
   lowercase SHA-256 digests from trusted build metadata. For a verified
   skin manifest use `assets.skin_catalog(m, budget, chunk)` to assign
   mesh slot 0 and clip slot 1.
2. `c.load(slot)` reserves that resource's entire byte length and returns
   a generation-tagged handle. Only one active handle per slot is allowed.
3. `c.request(handle)` returns an optional range. Read one to `limit`
   bytes starting at `offset`. Report completion using
   `c.supply(request, bytes)` or report failure with `c.missing(request)`.
   Poll the next range only after the previous response. Independent
   entries can make progress concurrently. Serialize mutations to a given
   catalog on the owning thread.
4. `c.status(handle)` reports Loading, Ready, Cancelled, Corrupt, Missing
   or Stale. Ready indicates a complete hash match. Typed format checks
   still occur at decode. Rejected empty, oversized, stale or
   out-of-order responses leave the current range pending.
5. Use `c.skin(mesh, clip)` on ready handles to obtain owned rig data,
   then `c.release(handle)` for each. For generic bytes use
   `c.take(handle)`, which transfers ownership and releases the slot.
   `c.cancel(handle)` terminates a pending load. Releasing a pending
   handle also invalidates its outstanding requests. Release terminal
   handles before retrying. Cancel any actual transport work separately.
   Handles are local to the originating catalog.

Only raw byte reservations count against the budget. Failed or cancelled
loads return their reservation immediately. Allocation, final SHA-256 and
typed decoding are synchronous. Schedule them off the frame thread when
needed. Limit caller buffers, metadata, decoded arrays and transport
queues separately. There is no internal worker, retry timer or cache policy.
