import io
import json
from pathlib import Path
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import check_vendor_origins as audit


class VendorOriginTests(unittest.TestCase):
    def test_matching_local_catalog_cannot_authorize_a_missing_source_file(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            folder = root / "vendor/proof-1.0.0"
            folder.mkdir(parents=True)
            files = {"Cargo.toml": b'[package]\nname="proof"\nversion="1.0.0"\n',
                     "src/lib.rs": b"pub fn run() {}"}
            archive = root / "proof-1.0.0.crate"
            with tarfile.open(archive, "w:gz") as tar:
                for name, data in files.items():
                    member = tarfile.TarInfo(f"proof-1.0.0/{name}")
                    member.size = len(data)
                    tar.addfile(member, io.BytesIO(data))
                    path = folder / name
                    path.parent.mkdir(exist_ok=True)
                    path.write_bytes(data)
            catalog = {"files": {name: audit.digest(data) for name, data in files.items()},
                       "package": audit.digest(archive.read_bytes())}
            manifest = folder / ".cargo-checksum.json"
            manifest.write_text(json.dumps(catalog))
            pin = dict(name="proof", version="1.0.0", vendored_path="vendor/proof-1.0.0",
                       crates_io_sha256=catalog["package"], vendored_catalog_sha256=audit.digest(manifest.read_bytes()))
            with patch.object(audit, "ROOT", root):
                self.assertEqual(audit.check_package(pin, [], root), [])
                (folder / "src/lib.rs").unlink()
                del catalog["files"]["src/lib.rs"]
                manifest.write_text(json.dumps(catalog))
                errors = audit.check_package(pin, [], root)
                self.assertIn("vendored catalog hash mismatch", errors)
                self.assertTrue(any(e.startswith("file src/lib.rs:") for e in errors))
                self.assertTrue(any(e.startswith("catalog entry src/lib.rs") for e in errors))
                with self.assertRaisesRegex(ValueError, "invalid Cargo VCS metadata omission"):
                    audit.check_package(dict(pin, cargo_vcs_omissions="src/lib.rs"), [], root)
