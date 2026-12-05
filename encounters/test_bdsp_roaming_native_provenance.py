import unittest
from bdsp_roaming_native_provenance import verify_wrappers,resolve_edges,WRAPPERS

class NativeProvenanceTests(unittest.TestCase):
    def test_wrapper_tails(self):
        graph={"windows":[dict(root=r,edges=[dict(operation="b",target=t)]) for r,t in WRAPPERS.items()]}
        self.assertEqual(len(verify_wrappers(graph)),4)
        graph["windows"][0]["edges"][0]["target"]=0
        with self.assertRaises(ValueError):verify_wrappers(graph)
    def test_edge_aliases(self):
        alias=dict(owner="File",name="Write")
        rows=resolve_edges([dict(site=4,target=8,operation="bl"),dict(site=12,operation="blr")],{8:[alias]})
        self.assertEqual(rows[0]["target_aliases"],[alias])
        self.assertEqual(rows[1]["target_aliases"],[])

if __name__=="__main__":unittest.main()
