import unittest
import tempfile
from pathlib import Path
from encounter_database import connect,insert,export_and_verify
from za_relationship_adapter import check_dimensions,check_spawners

class TestRelations(unittest.TestCase):
    def test_dimension_multiset(self):
        n=dict(spawner_native_id="s",dimension_type=0,rank_raw=1,pattern_raw=2,pattern_weight=100,weight=50)
        r=dict(spawner="s",type="0",rank="1",pattern="2",pattern_weight="100",weight="50")
        check_dimensions([n,n],[r,r])
        with self.assertRaises(ValueError):
            check_dimensions([n,n],[r])
    def test_duplicate_target_preserved(self):
        t=dict(native_id="e",weight=100,additional_level=0,time_raw=0,weather_raw=0,condition_count=2)
        s=dict(group=0,index=0,native_id="s",condition_count=1,ui_condition_count=0,targets=[t,t])
        r=dict(db="0",row="0",id="s",target_count="2",spawner_conditions="1",spawner_ui_conditions="0")
        e=dict(spawner_id="s",encounter_id="e",weight="100",additional_level="0",time="0",weather="0",target_conditions="2",spawner_conditions="1")
        check_spawners([s],[r],[e,e])
        with self.assertRaises(ValueError):
            check_spawners([s],[r],[e])
    def test_transform_duplicates_and_export(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            db=connect(root/"db.sqlite")
            try:
                src=insert(db,"source",game="ZA",edition="shared",layer="native",repository="r",revision="c",path="p",git_blob="g",bytes=0,sha256="s")
                for i in range(2):
                    insert(db,"za_transform",source_id=src,source_group=0,source_index=i,native_name="same",attach_enabled=0)
                self.assertEqual(export_and_verify(db,root)["za_transform"],2)
            finally:
                db.close()
