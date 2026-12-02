import unittest
from bdsp_personal_pkhex_diff import COUNT,ROW_SIZE,FIELD_MAP,decode_pk,compare,form_candidates

def fixtures():
    native=[dict(id=i,monsno=i,**{k:0 for k in FIELD_MAP}) for i in range(COUNT)]
    pk=[dict(index=i,monsno=i,**{k:0 for k in FIELD_MAP}) for i in range(COUNT)]
    return native,pk

class PersonalPKHeXDiffTests(unittest.TestCase):
    def test_offsets(self):
        raw=bytearray(COUNT*ROW_SIZE);base=481*ROW_SIZE
        raw[base+18]=255;raw[base+20]=140;raw[base+24:base+26]=bytes((26,0))
        raw[base+60:base+62]=(481).to_bytes(2,"little")
        row=decode_pk(raw)[481]
        self.assertEqual((row["monsno"],row["sex"],row["initial_friendship"],row["tokusei1"]),(481,255,140,26))
        with self.assertRaises(ValueError):decode_pk(raw[:-1])
    def test_explicit_identity_not_ordinal(self):
        native,pk=fixtures();native[1],native[2]=native[2],native[1]
        r=compare(native,pk)
        self.assertEqual(r["aligned"],COUNT)
        self.assertEqual(r["identical_rows"],COUNT)
        self.assertEqual(r["rows"][1]["id"],2)
    def test_difference_preserved(self):
        native,pk=fixtures();native[1]["basic_hp"]=33;native[2]["monsno"]=3
        r=compare(native,pk)
        self.assertEqual(r["aligned"],559)
        self.assertEqual(r["fields"]["basic_hp"],dict(matches=558,differences=1))
        self.assertEqual(r["unresolved"][0]["ordinal"],2)
    def test_target_mismatch_rejected(self):
        native,pk=fixtures();native[481]["sex"]=255
        with self.assertRaises(ValueError):compare(native,pk)
    def test_form_candidate_not_runtime_proof(self):
        native,pk=fixtures();pk[25]["form_max"]=2;pk[25]["form_index"]=500
        native[500]["monsno"]=pk[500]["monsno"]=25
        r,=form_candidates(native,pk)
        self.assertEqual(r["pkhex_index"],500)
        self.assertTrue(r["native_species_match"])
        self.assertFalse(r["native_runtime_verified"])

if __name__=="__main__":unittest.main()
