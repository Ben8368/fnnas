# SPDX-License-Identifier: GPL-2.0-only
"""Unit tests of per-device TLS identity generation and safe retries."""
from pathlib import Path
import runpy
import shutil
import subprocess
import tempfile
import unittest


root = Path(__file__).resolve().parents[4]
script = root / "fnnas-files/different-files/xiaomi-umi/rootfs/usr/local/libexec/umi-share-tls"
install = runpy.run_path(str(script))["install"]


@unittest.skipUnless(shutil.which("openssl"), "requires OpenSSL")
class ShareTlsTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.config, self.state = (Path(scratch.name) / name for name in ("config", "state"))
        self.config.mkdir()
        self.state.mkdir(mode=0o700)

    def test_matching_separate_keys_and_retry_after_partial_install(self):
        install(self.config, self.state)
        web_cert = self.config / "ssl.crt/ca.crt"
        ftp_cert = self.config / "ssl.crt/server.crt"
        ftp_key = self.config / "ssl.key/server.key"
        original_cert, original_key = ftp_cert.read_bytes(), ftp_key.read_bytes()
        self.assertNotEqual(web_cert.read_bytes(), original_cert)
        self.assertEqual(ftp_key.stat().st_mode & 0o777, 0o600)
        text = subprocess.check_output(["openssl", "x509", "-in", str(ftp_cert), "-noout", "-text"])
        self.assertIn(b"CA:FALSE", text)
        self.assertIn(b"IP Address:172.16.42.1", text)
        ftp_key.unlink()
        install(self.config, self.state)
        self.assertEqual((ftp_cert.read_bytes(), ftp_key.read_bytes()), (original_cert, original_key))

    def test_does_not_replace_partial_existing_vendor_identity(self):
        directory = self.config / "ssl.crt"
        directory.mkdir()
        cert = directory / "ca.crt"
        cert.write_bytes(b"existing vendor certificate")
        with self.assertRaisesRegex(ValueError, "Incomplete existing TLS identity"):
            install(self.config, self.state)
        self.assertEqual(cert.read_bytes(), b"existing vendor certificate")
        self.assertFalse((self.config / "ssl.key/ca.key").exists())
