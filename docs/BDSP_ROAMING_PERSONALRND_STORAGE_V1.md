# BDSP V14.1 — PersonalRnd storage
2026-12-04. CI 47344963203 and 47345360607 passed all 16 workflows.
14 valid stores, 14 guards, 18 canonical and 14 diagnostic consumer
cases matched; 64 initialization/identity fragment executions passed.
UInt32 0xffffffff is fixed, UInt64 all-ones is random sentinel.
CoreParam getter forwards object +0x20 to Accessor getter.
Accessor array at +0x18 selects element data +0x20 when nonempty.
Getter loads W0 from selected address; setter stores W20 there after
DecodeAndCheckIllegalWrite and before UpdateChecksumAndEncode.
Both registered getter returns and setter parameter are UInt32.

New audit composes seven original fragments per case for nine seeds
and two roaming slots, plus eight pointer-selection cases (134 total).
Full synthetic memory comparison at each step. The null/empty checks
stop before subsequent dereferences. Full decoder/encoder/checksum and
runtime allocation are not executed. This is not yet PKHeX EC field
equivalence or a genuine save proof. New CI pending.
