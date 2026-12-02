import unittest
from bdsp_personal_accessor_audit import classify_reads,index_evidence

class PersonalAccessorTests(unittest.TestCase):
    def test_read_classification_requires_two_returns(self):
        layout={"fields":[{"name":"sex","offset_candidate":46},{"name":"other","offset_candidate":47}]}
        samples=[]
        for value in (201,17):
            pattern=bytearray(64);pattern[46]=value
            samples.append(dict(status="returned",actual=value,pattern=pattern.hex(),
                reads=[dict(offset=46,width=1,site=100)]))
        self.assertEqual(classify_reads(samples,layout),[dict(field="sex",offset=46,width=1,site=100,signed=False)])
        samples[1]["status"]="instruction_limit"
        self.assertEqual(classify_reads(samples,layout),[])
    def test_nonmatching_return_rejected(self):
        layout={"fields":[{"name":"sex","offset_candidate":46}]}
        s=dict(status="returned",actual=1,pattern=bytes(64).hex(),reads=[dict(offset=46,width=1,site=100)])
        self.assertEqual(classify_reads([s,s],layout),[])
    def test_index_does_not_assume_ordinal(self):
        rows=[dict(id=i+1,monsno=1,form_index=0,form_max=1,valid_flag=1) for i in range(560)]
        add=[dict(monsno=1,formno=0,valid_flag=1) for _ in range(651)]
        r=index_evidence(rows,add)
        self.assertEqual(r["id_equals_ordinal"],0)
        self.assertEqual(r["unique_species"],1)
        self.assertFalse(r["runtime_data_id_verified"])
        self.assertEqual(r["duplicate_explicit_add_keys"],[[1,0]])
if __name__=="__main__":unittest.main()
