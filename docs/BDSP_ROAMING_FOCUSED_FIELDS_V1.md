# BDSP V12.8 focused native field evidence

CI 47275287762 at 015e9a3 passed. SavePayloadCallers reported six signatures
and 16 direct references. Save and SaveAsync are static and consume Byte[]
in X0. makeSaveDataHash is an instance method with ref Byte[] parameter.
CustomSaveOperation and CustomSaveAsyncOperation load X20 from [X19,#0x820]
at 47103876 and 47105172 respectively. Four verification callsites trace
back to GetLoadedData return values through register copies.
NativeProvenance identified EncountResult constructor 26946672 with
STR W8,[X19,#0x48] at 26946932. Three direct constructor references were
reported. This is not full X20 object provenance.

The focused audit resolves registered Byte[] field candidates at +0x820,
keeps focused read/write instruction witnesses, traces the base register,
retains byref hash call approaches, and traces constructor store value/base.
It does not assume any matching offset proves object identity, or that
managed offsets equal serialized offsets. No actual saves accessed.
New CI pending.
