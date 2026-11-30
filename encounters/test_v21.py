import unittest
import tempfile
from pathlib import Path
from modern_catalog_adapter import match_za,rows_csv
from encounter_database import connect,insert,export_and_verify

def native():
    return dict(db=0,row=0,id="x",dev=810,form=1,level_min=3,level_max=5,gender=0,rare=0x1fffffff,nature=0)

def derived():
    return {k:str(v) for k,v in native().items()}|{"rare":"0x1FFFFFFF","national":"25"}

class TestModern(unittest.TestCase):
    def test_dev_namespace(self):
        match_za([native()],[derived()])
    def test_mismatch(self):
        with self.assertRaises(ValueError):
            match_za([native()],[derived()|{"dev":"25"}])
        with self.assertRaises(ValueError):
            match_za([native()],[])
    def test_csv_strict(self):
        self.assertEqual(rows_csv(b"a,b\n1,2\n",["a","b"],True),[{"a":"1","b":"2"}])
        with self.assertRaises(ValueError):
            rows_csv(b"a,b\n1\n",["a","b"],True)
    def test_catalog_link_export(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            db=connect(root/"db.sqlite")
            try:
                def src(i,layer):
                    return insert(db,"source",game="ZA",edition="shared",layer=layer,repository="r",revision="c",path=str(i),git_blob="g",bytes=0,sha256="s")
                a,b=src(1,"native"),src(2,"derived_catalog")
                n=insert(db,"catalog_record",source_id=a,source_group=0,source_index=0,kind="native",native_dev_no=810,evidence_status="test",properties_json="{}")
                insert(db,"catalog_record",source_id=b,source_group=0,source_index=0,kind="derived",native_dev_no=810,national_species_candidate=25,native_record_id=n,evidence_status="test",properties_json="{}")
                self.assertEqual(export_and_verify(db,root)["catalog_record"],2)
            finally:
                db.close()
