import unittest
from bdsp_personal_native_inventory import array_evidence,discover,PML,PIN

class NativePersonalInventoryTests(unittest.TestCase):
    def test_explicit_id_not_ordinal(self):
        data={"Data":[{"monsno":481,"formno":0,"sex":255,"ability1":26},
                      {"monsno":488,"formno":0,"sex":254,"ability1":26},
                      {"monsno":1,"formno":0,"sex":31,"ability1":65}]}
        rows=list(array_evidence(data))
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]["explicit_species_keys"],["monsno"])
        self.assertEqual([r["values"]["monsno"] for r in rows[0]["target_rows"]],[481,488])
        self.assertEqual([r["ordinal"] for r in rows[0]["target_rows"]],[0,1])
    def test_no_species_inference(self):
        rows=list(array_evidence({"Data":[{"sex":255,"ability1":26}]*489}))
        self.assertEqual(rows[0]["explicit_species_keys"],[])
        self.assertEqual(rows[0]["target_rows"],[])
    def test_tree_discovery_pins_directory(self):
        parts=PML.split("/")
        def tree(sha):
            if sha==PIN:i=0
            elif sha.startswith("dir"):i=int(sha[3:])
            else:raise ValueError("unknown tree")
            if i<len(parts):return [dict(path=parts[i],type="tree",sha="dir"+str(i+1))]
            return [dict(path="personal",type="blob",sha="blob",size=42)]
        self.assertEqual(discover(tree),[dict(path=PML+"/personal",git_blob="blob",bytes=42)])
    def test_missing_component_fails(self):
        with self.assertRaises(ValueError):discover(lambda _:[])

if __name__=="__main__":unittest.main()
