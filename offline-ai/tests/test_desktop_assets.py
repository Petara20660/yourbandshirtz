from __future__ import annotations

import plistlib
import struct
import subprocess
import unittest
from pathlib import Path

from offline_ai import __version__

ROOT = Path(__file__).resolve().parents[1]
DESKTOP = ROOT / "desktop"


class DesktopAssetTests(unittest.TestCase):
    def test_info_plist_matches_package_version(self) -> None:
        with (DESKTOP / "Info.plist").open("rb") as handle:
            plist = plistlib.load(handle)
        self.assertEqual(plist["CFBundleExecutable"], "OfflineAI")
        self.assertEqual(plist["CFBundleIconFile"], "AppIcon")
        self.assertEqual(plist["CFBundleShortVersionString"], __version__)
        self.assertEqual(plist["CFBundlePackageType"], "APPL")

    def test_icon_is_1024_pixel_rgba_png(self) -> None:
        data = (DESKTOP / "icon.png").read_bytes()
        self.assertEqual(data[:8], b"\x89PNG\r\n\x1a\n")
        self.assertEqual(struct.unpack(">II", data[16:24]), (1024, 1024))
        self.assertEqual(data[24:26], b"\x08\x06")

    def test_launcher_is_offline_and_uses_desktop_module(self) -> None:
        launcher = (DESKTOP / "launcher.sh").read_text(encoding="utf-8")
        self.assertEqual(launcher.count("__OFFLINE_AI_PYTHON__"), 1)
        self.assertIn("HF_HUB_OFFLINE=1", launcher)
        self.assertIn("TRANSFORMERS_OFFLINE=1", launcher)
        self.assertIn("DIFFUSERS_OFFLINE=1", launcher)
        self.assertIn("-m offline_ai.desktop", launcher)

    def test_shell_scripts_parse(self) -> None:
        for name in ("launcher.sh", "build_macos_app.sh"):
            with self.subTest(script=name):
                result = subprocess.run(["bash", "-n", str(DESKTOP / name)], capture_output=True, text=True)
                self.assertEqual(result.returncode, 0, result.stderr)

    def test_builder_contains_all_iconset_sizes(self) -> None:
        builder = (DESKTOP / "build_macos_app.sh").read_text(encoding="utf-8")
        for name in (
            "icon_16x16.png",
            "icon_16x16@2x.png",
            "icon_32x32.png",
            "icon_32x32@2x.png",
            "icon_128x128.png",
            "icon_128x128@2x.png",
            "icon_256x256.png",
            "icon_256x256@2x.png",
            "icon_512x512.png",
            "icon_512x512@2x.png",
        ):
            self.assertIn(name, builder)


if __name__ == "__main__":
    unittest.main()
