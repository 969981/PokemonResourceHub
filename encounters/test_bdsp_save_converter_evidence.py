import unittest
from bdsp_save_converter_evidence import pin,EXPECTED
class ConverterEvidenceTests(unittest.TestCase):
    def test_registration(self):
        rows=[dict(address=i,type_aliases=[dict(definition_index=i)],marshal_to_native=v[0],marshal_from_native=v[1],marshal_cleanup=v[2]) for i,v in EXPECTED.items()]
        p=dict(table_candidates=[dict(count=597,unique_type_count=597,selected=rows)],target_row_candidates=[r|dict(neighbor_shape_matches=[True]*4) for r in rows])
        self.assertEqual(pin(p)["count"],597)
        rows[0]["marshal_to_native"]=0
        with self.assertRaises(ValueError):pin(p)
if __name__=="__main__":unittest.main()
