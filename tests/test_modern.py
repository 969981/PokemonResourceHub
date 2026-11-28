import tempfile
import unittest
import json
import hashlib
import struct
from pathlib import Path
from resourcehub.database.modern import verify_package,package_specs

class ModernPackageTests(unittest.TestCase):
    def test_byte_and_manifest_verification(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)
            (p/"png").mkdir();(p/"_index").mkdir();(p/"_evidence").mkdir()
            data=b"\x89PNG\r\n\x1a\n"+struct.pack(">I",13)+b"IHDR"+struct.pack(">II",1,2)
            img=p/"png/a.png";img.write_bytes(data)
            sha=hashlib.sha256(data).hexdigest()
            spec=package_specs()["LGPE"]
            m={"schema_version":1,"game":"LGPE","group":"core","version":spec["version"],"source_revision":spec["revision"],"repository":spec["repository"],"files":1,"unique_hashes":1,"evidence_hashes":{}}
            (p/"manifest.json").write_text(json.dumps(m))
            (p/"_index/files.json").write_text(json.dumps([{"path":"png/a.png","byte_size":len(data),"sha256":sha,"width":1,"height":2}]))
            self.assertEqual(len(verify_package(p,package_specs())[1]),1)
            img.write_bytes(data+b"x")
            with self.assertRaisesRegex(ValueError,"PNG verification failed"):verify_package(p,package_specs())
