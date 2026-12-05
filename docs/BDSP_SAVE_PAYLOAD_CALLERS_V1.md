# BDSP V12.6 — native save payload caller inventory

V12.5 encounter CI 47273695645 was queued at the start of this iteration.
This audit is independent of that output. It reuses the pinned cross-image
method registration and field type table, identifies six SaveSystem/PlayerWork
methods, decodes their parameter and return type registrations, identifies
Byte[] candidates and scans direct callsites. It preserves bounded CFG reaching
definitions and indirect-branch blockers. ARM64 integer/reference argument
registers are candidates only; aggregate and floating-point cases stop the
inference. Unknown owners and uncovered windows remain visible.

No runtime type, complete payload production, actual-save read, or native
serialized offset is claimed. CI pending.
