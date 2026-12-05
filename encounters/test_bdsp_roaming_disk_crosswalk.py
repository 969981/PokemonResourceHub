import json
from pathlib import Path
import unittest
from bdsp_roaming_disk_crosswalk import crosswalk
from bdsp_roaming_save_data_core import OFFSETS,FIELD_KINDS,FORMATS
import struct
class DiskCrosswalkTests(unittest.TestCase):
    def test_reference(self):
        ref=json.loads((Path(__file__).resolve().parent.parent/"docs/BDSP_ROAMING_SAVE_REFERENCE_V1.json").read_text())
        fields={n:dict(offset=o,format=FORMATS[FIELD_KINDS[n]],width=struct.calcsize("<"+FORMATS[FIELD_KINDS[n]])) for n,o in OFFSETS.items()}
        core=dict(fields=fields,stride=32)
        layout=dict(encounter=dict(size_words=[96,392]))
        self.assertEqual([r["save_offset"] for r in crosswalk(ref,core,layout)],[588472,588504])
        ref["records"][0]["fields"][0]["width"]=2
        with self.assertRaises(ValueError):crosswalk(ref,core,layout)
