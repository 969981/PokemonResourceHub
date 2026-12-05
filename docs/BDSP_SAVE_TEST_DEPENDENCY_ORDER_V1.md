# BDSP V13.4 — native test dependency ordering
2026-12-04

Encounter CI 47322501276 at e402a6c failed during unittest discovery:
262 tests, one error, ten skipped. The stack regression directly imports
Unicorn through execute(), but the pinned capstone/unicorn installation
was later in the native integration step. Thus the new stack test did
not execute and the previous parent replay fix remains unverified.
Seven other workflows passed. Missing artifacts are downstream effects.

Move the existing pinned installation (capstone 5.0.6, unicorn 2.1.4)
before test discovery; remove the redundant later installation. Do not
skip the regression or relax any original instruction or memory checks.
This is a CI ordering fix, not a new original-game evidence result.
The existing reverse converter instruction output remains enabled.
No real save is read or modified. CI pending.
