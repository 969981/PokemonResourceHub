# Switch EncounterDatabaseCore V9.4 — capture identity entry and versioned rare type

## Accepted results
CI 46828347976 job 143278931574 success: classifier 80/80 and correction 240/240, SetMyStatus 8 call and 8 operand anchors. Artifact 15579676429 contains three direct callers to SetMyStatus: SetFromCapture 45796112 site 45796312; SetFromEggTaken 45797184 site 45797328; SetFromEggBirth 45797488 site 45797868.

## SetFromCapture
Read actual artifact locally. Window 400 bytes, SHA256 cd73c6ed5b51887c3fe20362fa1f9aeb2aa11b841cb600ba0bcae3213c44b303. Metadata static method index 33440, parameters pParam, pMystatus, placeNo. IsEgg guard 45796152; SetPlaceTime 45796300; original pParam and pMystatus forwarded via x19/x21 at 45796304 and 45796308, SetMyStatus call 45796312; GetLevel 45796324, SetMemories 45796344, SetCassetteVersion 45796440, GetGetBall 45796452, SetGetBall 45796476. Verified all 12 selected call and five operand anchors locally against accepted artifact. This establishes capture-specific identity rewrite, not yet proof every roaming battle routes here. New reverse audit scans both direct caller and next hop.

## RareType wrapper
CalcRareColorType 38460176 window 176 bytes SHA256 73160f0513de3919c02fa0626be17945456d11c0a4411d6e9a7493b3830f8a23. Signature id,rnd,cassetVersion,isEventGetPoke. Calls CalcRareColorTypeByID 38460288; TST w0,#0xff 38460292, CSET w8,ne 38460296, CMP w20,#0x22 38460300, CSET w9,eq 38460308, ORR w9,w9,w19 38460316, TST w9,w8 38460324, MOV w8,#2 38460328, CSEL w0,w8,w0,ne 38460332. For boolean event argument: return 2 if ordinary classification nonzero and (version==34 or event); otherwise return ordinary classification. Do not infer version enum name without original enum evidence. Nonshiny stays nonshiny. This describes classification, not a PID mutation.

## New gates
e35ac79 verifies SetFromCapture and scans upstream references. 6a07527 adds 960 wrapper cases (80 ID/PID pairs x 6 version values x 2 event flags). Original classifier called within original wrapper subregion, synthetic initialized metadata and callee-saved input registers. 6e69855 and 467e54f reserve 64 bytes of synthetic frame to safely execute original epilogue and stop before RET, not full wrapper entry or return. Pending CI, no new dynamic result claimed. No raw binary committed, no main merge.
