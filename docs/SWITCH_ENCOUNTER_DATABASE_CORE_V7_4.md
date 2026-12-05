# Switch EncounterDatabaseCore V7.4 — native tail composition

## Accepted V7.2
Run 46792079027 job 143156761341 succeeded: gender 1024/1024, size 96/96, original six-byte jump table SHA256 dfd0339266c96e41d939abcf0c1d0b8f633b3bb4fbd996cddcb19fec6156a296. Exact mode mapping 256:129+128, 257:16, 258:32+16, 259:160+48, 260:32+208, 261:16+240. Gender arithmetic starts after PersonalData lookup; actual lookup is still unverified.
## V7.4
Read full original FixInitSpec operands from artifact 15562801730. Nature at +66, fixed friendship at +80 skips lookup via branches 33898636/33898692. Height +88 helper call 33898768, weight +86 helper call 33898784, final store 33898788. Added continuous native tail replay 33898608..33898792 with no runtime stubs, original read-only size table. 324 vectors: six seeds, three nature inputs, three fixed friendship values, six size pairs. Compare fields, ordered RNG bounds, final state and boundary.
Added explicit PersonalTraits adapter (caller-supplied values only) for fixed form, gender selection/correction, base friendship and ability mapping. Static correction and lookup are not dynamically verified. Random form needs separately resolved species/form row. No real Mesprit/Cresselia generation claim.
V7.3 run 46792541502 was still running at first inspection. V7.4 CI pending. No raw game payload committed; no merge.
