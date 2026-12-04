# BDSP V13.6 — original bidirectional record copy replay
2026-12-04

CI 47327687644 at 04a28d0 passed (265 initial tests; all three raw
inspection tests passed). Prior CI 47325845903 also passed.
Parent argument cases 6/6, paired record cases 8/8, guard cases 3/3,
first record cases 4/4. Both parent bases are uniquely derived from
their respective entry registers in the bounded direct CFG.
Original reverse converter 1983136 allocates two elements (1983364)
and stores the returned pointer through the managed field at +0x40
(1983372). Its copy fragment 1983388–1983428 uses input +0x13c/+0x15c
and array +0x20/+0x40. Both directions copy the entire 64 bytes.
The actual external allocator/write barrier are not replayed.

New test vectors: all-zero, all-FF, pattern, reversed pattern, and
64 independent single-byte mutations, including all twelve unknown
bytes. Each performs forward, roundtrip reverse, and independent
reverse with a distinct destination pattern, comparing the entire
synthetic memory image. 68 vectors, 204 planned local executions.
A separate vector coverage unit test is included. CI pending.
No genuine save file, live registration, complete converter or actual
disk write execution is claimed. No save file is modified.
