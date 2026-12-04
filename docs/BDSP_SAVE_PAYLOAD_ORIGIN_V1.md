# BDSP V12.7 — transitive save payload register provenance

V12.5 and V12.6 encounter workflows were in progress at the start of this
iteration. Their test-discovery steps were successful. No new native result
is inferred from those running jobs.

The save payload caller inventory now follows full-width MOV chains through
may-reaching definitions, including callee-saved register copies. It distinguishes
X0 candidate call results from other caller-saved clobbers, null constants,
entry live-ins, memory loads, unknown instructions and unreachable direct CFG
paths. The trace has an eight-level bound and cycle detection. A candidate
call result is not a verified Byte[] producer; memory and indirect paths remain
unresolved. Tests cover copy chains, clobbers, load/narrow-copy boundaries,
unreachable paths, null and cycles. No save file is accessed or modified.
Native disk offset proof remains open.
