import hashlib
import json
import struct
import tempfile
import unittest
from pathlib import Path
from bdsp_roaming_raw_save_inspection import inspect_bytes,inspect_file,REFERENCE,LENGTH,VERSION,UNKNOWN
from bdsp_roaming_hash_index_audit import HASH_OFFSET,HASH_LENGTH

def fixture():
    data=bytearray(LENGTH)
    struct.pack_into("<I",data,0,VERSION)
    for i,off in enumerate((588472,588504)):
        struct.pack_into("<iQII",data,off,-1-i,0x1122334455667788+i,481 if i==0 else 488,123+i)
        data[off+20]=50
        struct.pack_into("<I",data,off+24,2+i)
        data[off+28]=1+i
        for j in UNKNOWN:data[off+j]=j+i
    data[HASH_OFFSET:HASH_OFFSET+HASH_LENGTH]=hashlib.md5(data,usedforsecurity=False).digest()
    return bytes(data)

class RawInspectionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ref=json.loads(REFERENCE.read_text())
    def test_two_records_and_unknown_bytes(self):
        data=fixture();r=inspect_bytes(data,self.ref)
        self.assertTrue(r["checksum_reference_matches"])
        self.assertEqual([x["offset"] for x in r["records"]],[588472,588504])
        self.assertEqual([x["fields"]["MonsNo"] for x in r["records"]],[481,488])
        self.assertEqual([x["fields"]["ZoneIDIndex"] for x in r["records"]],[-1,-2])
        self.assertEqual(r["records"][1]["unknown_bytes"],{str(j):j+1 for j in UNKNOWN})
        self.assertFalse(r["actual_game_origin_verified"])
    def test_reject_length_version_checksum(self):
        data=fixture()
        for bad in (b"",data[:-1],data+b"\0",struct.pack("<I",51)+data[4:],data[:588472]+bytes([data[588472]^1])+data[588473:]):
            with self.assertRaises(ValueError):inspect_bytes(bad,self.ref)
    def test_read_only_file(self):
        data=fixture()
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"SaveData.bin";path.write_bytes(data)
            r=inspect_file(path,self.ref)
            self.assertEqual(path.read_bytes(),data)
            self.assertEqual(r["sha256"],hashlib.sha256(data).hexdigest())
            self.assertEqual(list(Path(d).iterdir()),[path])
if __name__=="__main__":unittest.main()
