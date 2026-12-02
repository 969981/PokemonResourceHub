import unittest
from bdsp_native_roaming_personal_replay import load_personal,prefix_inputs,SOURCE_BLOB
from bdsp_personal_native_inventory import PIN,REPO,PML

def fixture():
    values=[dict(monsno=s,form_index=0,form_max=1,sex=g,initial_friendship=f,tokusei1=26,tokusei2=26,tokusei3=26)
        for s,g,f in ((481,255,140),(488,254,100))]
    obj=dict(name="PersonalTable",status="fully_consumed",path_id=1,object_sha256="fixture",
        arrays=[dict(path=["Personal"],count=560,explicit_species_keys=["monsno"],
            target_rows=[dict(ordinal=i,values=v) for i,v in enumerate(values)])])
    return dict(repository=REPO,commit=PIN,reports=[dict(source=dict(path=PML+"/personal_masterdatas",
        git_blob=SOURCE_BLOB,bytes=125957),nodes=[dict(monobehaviours=[obj])])])
class PersonalReplayTests(unittest.TestCase):
    def test_explicit_species_key(self):
        rows=load_personal(fixture())
        self.assertEqual(rows[481][0].gender_ratio,255)
        self.assertEqual(rows[488][0].base_friendship,100)
        self.assertEqual(rows[481][1]["row_ordinal"],0)
        self.assertEqual(rows[488][0].abilities,(26,26,26))
    def test_reject_wrong_revision(self):
        d=fixture();d["commit"]="unknown"
        with self.assertRaises(ValueError):load_personal(d)
    def test_reject_duplicate_species(self):
        d=fixture();a=d["reports"][0]["nodes"][0]["monobehaviours"][0]["arrays"][0]
        a["target_rows"].append(a["target_rows"][0])
        with self.assertRaises(ValueError):load_personal(d)
    def test_synthetic_config(self):
        self.assertEqual(prefix_inputs(1)["guarantees"],3)
        self.assertEqual(prefix_inputs(1)["level"],50)
if __name__=="__main__":unittest.main()
