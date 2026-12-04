# BDSP V13.3 — parent boundary stack regression

CI 47299044206 at 30ab5d5 failed in parent_boundary with
"parent encounter argument replay mismatch"; the missing artifact was
a downstream consequence. Seven other workflows passed. The reverse
parent approach writes at SP+0x410. With a 1024-byte reservation and
16-byte top margin, that address equals STACK+4*PAGE, outside the
mapped stack. The previous generic error did not record which sample
failed, so this is a source-derived diagnosis pending rerun.

Reserve the entire observed store extent aligned to 16 bytes, and report
root, base, status, last instruction, captured registers and changed bytes
on failure. Add a synthetic STR regression exercising the old and corrected
stack reservation. Keep all native byte anchors, memory isolation and
expected-register checks unchanged. Emit the bounded reverse converter
instructions in CI for precise subsequent native-copy analysis.
The 17 original local replays still require a successful rerun; no disk
or end-to-end serialization proof is claimed.
