"""Offline tests. No Wine session, USB connection, downloads or admin rights."""
import hashlib
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import zipfile

import duo


def pe(path, cpu=b"\x64\x86"):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"MZ" + bytes(58) + (64).to_bytes(4, "little") + b"PE\0\0" + cpu)


class DuoTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "home with spaces"
        self.dx = self.path / "dxvk"
        for file in duo.DLLS:
            pe(self.dx / file)
        self.data = self.path / "data"
        self.root = self.data / duo.NAME
        self.prefix = self.root / "prefix"
        self.app = self.prefix / duo.APP.relative_to(duo.PREFIX)
        self.fonts = self.prefix / duo.FONTS.relative_to(duo.PREFIX)
        self.menu = self.data / "applications" / duo.DESKTOP.name
        override = patch.multiple(duo, DATA=self.data, ROOT=self.root, PREFIX=self.prefix,
                                  APP=self.app, FONTS=self.fonts, DESKTOP=self.menu,
                                  MARK=self.root / ".managed-by-duo")
        override.start()
        self.addCleanup(override.stop)
        self.args = duo.argparse.Namespace(installer=None, allow_untested=False, dxvk_dir=self.dx)

    def test_install_repair_and_uninstall(self):
        """Emulate the two MSI installers and keep actual file and menu operations."""
        calls = []
        def run(argv, **kwargs):
            if argv[0] == "wine":
                self.assertEqual(kwargs["env"]["WINEPREFIX"], str(self.prefix))
                self.assertNotIn("dxgi", kwargs["env"]["WINEDLLOVERRIDES"])
                calls.append(argv[-1])
                if argv[-1] == "main.msi":
                    pe(self.app)
                else:
                    self.fonts.mkdir(parents=True)
                    for f in duo.FONT_NAMES:
                        (self.fonts / f).touch()
            elif argv[0] == "desktop-file-validate":
                real_run(argv, **kwargs)

        real_run = subprocess.run
        with patch.object(duo, "tool", side_effect=lambda name: name), \
             patch.object(duo, "unpack", return_value=(Path("main.msi"), Path("fonts.msi"))), \
             patch.object(duo.subprocess, "run", side_effect=run):
            duo.install(self.args)
            (self.app.parent / "dxgi.dll").unlink()
            duo.install(self.args)
        self.assertEqual(calls, ["main.msi", "fonts.msi"])
        self.assertIn("Terminal=false", self.menu.read_text())
        self.assertIn(str(self.root / "duo.py"), self.menu.read_text())
        self.assertTrue((self.root / "duo.py").is_file())
        for lib in duo.DLLS:
            self.assertEqual((self.app.parent / lib).read_bytes(), (self.dx / lib).read_bytes())
        with patch.object(os, "chdir"), patch.object(os, "execvpe") as start:
            duo.launch()
            exe, args, env = start.call_args.args
            self.assertEqual(args, ["wine", str(self.app)])
            self.assertIn("dxgi,d3d10core,d3d11=n", env["WINEDLLOVERRIDES"])
        duo.uninstall()
        self.assertFalse(self.menu.exists())
        self.assertFalse(self.root.exists())
        self.assertTrue(next(self.data.glob("*.backup-*/prefix/drive_c/windows/Fonts")).is_dir())

    def test_keeps_unrelated_data(self):
        self.root.mkdir(parents=True)
        with self.assertRaises(RuntimeError):
            duo.uninstall()
        self.assertTrue(self.root.exists())
        self.root.rmdir()
        self.menu.parent.mkdir()
        self.menu.write_text("personal entry")
        with self.assertRaises(RuntimeError):
            duo.install(self.args)
        self.assertEqual(self.menu.read_text(), "personal entry")

    def test_symlink_refusal(self):
        self.data.mkdir()
        self.root.symlink_to(self.dx, target_is_directory=True)
        with self.assertRaises(RuntimeError):
            duo.uninstall()
        self.assertTrue(self.dx.is_dir())

    def test_dxvk_must_be_complete_and_x64(self):
        self.assertEqual(duo.find_dxvk(self.dx), self.dx.resolve())
        pe(self.dx / "d3d11.dll", b"\x4c\x01")
        with self.assertRaises(RuntimeError):
            duo.find_dxvk(self.dx)
        (self.dx / "d3d11.dll").unlink()
        with self.assertRaises(RuntimeError):
            duo.find_dxvk(self.dx)

    def test_no_automatic_opt_out(self):
        self.args.allow_untested = True
        with patch.object(duo, "tool", return_value="wine"), self.assertRaisesRegex(
                RuntimeError, "requires --installer"):
            duo.install(self.args)
        self.assertFalse(self.root.exists())

    def test_rejects_unrecognized_msi(self):
        source = self.path / "different.msi"
        source.write_bytes(b"incorrect")
        with self.assertRaisesRegex(RuntimeError, "unknown build"):
            duo.unpack(source, self.path)

    def test_ambiguous_zip(self):
        source = self.path / "duo.zip"
        with zipfile.ZipFile(source, "w") as z:
            z.writestr("a.msi", b"first")
            z.writestr("b.msi", b"second")
        with self.assertRaisesRegex(RuntimeError, "Expected one"):
            duo.unpack(source, self.path)

    def test_zip_fixed_output_name_and_font_stream(self):
        source = self.path / "duo.zip"
        with zipfile.ZipFile(source, "w") as z:
            z.writestr("../untrusted.msi", b"sample")
        def simulate_7zip(args, stdout, **kwargs):
            self.assertEqual(args[-1], duo.FONT_STREAM)
            stdout.write(bytes.fromhex("d0cf11e0a1b11ae1"))
        with patch.object(duo, "MSI_SHA256", hashlib.sha256(b"sample").hexdigest()), \
             patch.object(duo, "tool", return_value="7z"), \
             patch.object(duo.subprocess, "run", side_effect=simulate_7zip):
            msi, fonts = duo.unpack(source, self.path)
        self.assertEqual(msi.name, "app.msi")
        self.assertFalse((self.path.parent / "untrusted.msi").exists())
        self.assertTrue(fonts.is_file())

    def test_rule_matches_only_duo_hid(self):
        rule = Path(__file__).resolve().parents[1] / "70-rodecaster-duo.rules"
        active = [s for s in rule.read_text().splitlines() if s and not s.startswith("#")]
        self.assertEqual(active, ['SUBSYSTEM=="hidraw", ATTRS{idVendor}=="19f7", '
                                  'ATTRS{idProduct}=="0095", TAG+="uaccess"'])


if __name__ == "__main__":
    unittest.main()
