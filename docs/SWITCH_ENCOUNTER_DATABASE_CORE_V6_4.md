# Switch EncounterDatabaseCore V6.4 — chained native RNG differential

V6.3 run 46637757236 was queued initially and running at this round's last inspection. Do not treat the 28 planned samples as accepted native executions until its actual logs are available.

## Implementation
- If and only if the initial NextUInt differential yields exactly one model, execute four 64-step native state chains (256 total transitions) and compare every returned word and two state words with the candidate model. Stop each chain at its first mismatch; preserve failing step, values, and status.
- With the unique model's object-state offset, test three wrapper pointer offsets, four initial state pairs, six positive bounds (1, 6, 25, 32, 0x80000001, 0xffffffff): 72 conditional differential samples. Compare remainder and multiply-high candidates, requiring complete returns and correct state transition for every sample within a pointer-offset group. No arbitrary rejection sampling or zero-bound inference.
- Include Capstone operand evidence for the three replay windows so the original arithmetic can be inspected alongside the dynamic comparison.
- Add pure unit tests for bound mapping discrimination, mismatch rejection, and sequential replay stop behavior.
- Keep constructor execution isolated: unsupported IL2CPP dependencies are still reported, not bypassed. Seed expansion, exact IV deduplication, universal recurrence proof, and full Pokemon generation remain unverified.
- Local Capstone and Unicorn are unavailable; CI is the real acceptance gate. No raw game entities committed.
