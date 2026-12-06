import tempfile
import unittest
from pathlib import Path
import sys

REPO_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_DIR / "scripts"))
import port_oxygenos15 as port


class OxygenOS15PortTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.work = Path(self.tmp.name)
        (self.work / "system" / "system" / "etc" / "init").mkdir(parents=True)
        (self.work / "system" / "my_product").mkdir(parents=True)  # Empty mountpoint replaced by symlink
        (self.work / "product" / "etc").mkdir(parents=True)
        (self.work / "system_ext" / "etc" / "vintf").mkdir(parents=True)
        (self.work / "my_product" / "etc").mkdir(parents=True)
        (self.work / "config").mkdir(parents=True)
        (self.work / "system" / "system" / "build.prop").write_text("ro.vendor.radio.5g=1\n", encoding="utf-8")
        (self.work / "product" / "etc" / "build.prop").write_text("ro.product.product.device=CPH2605\n", encoding="utf-8")
        (self.work / "system_ext" / "etc" / "build.prop").write_text("ro.product.system_ext.device=CPH2605\n", encoding="utf-8")
        (self.work / "my_product" / "build.prop").write_text("ro.oplus.display.rc=1\nro.product.name=CPH2605\n", encoding="utf-8")
        (self.work / "my_product" / "etc" / "feature.xml").write_text("<f/>\n", encoding="utf-8")
        (self.work / "config" / "my_product_fs_config").write_text("/my_product/etc/feature.xml 0 0 0644\n", encoding="utf-8")
        (self.work / "config" / "my_product_file_contexts").write_text("/my_product/etc/feature\\.xml u:object_r:my_product_file:s0\n", encoding="utf-8")
        (self.work / "system_ext" / "etc" / "vintf" / "manifest.xml").write_text(
            '<manifest version="1.0" type="framework">\n</manifest>\n', encoding="utf-8"
        )

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_merge_my_partitions_and_metadata(self) -> None:
        stats: dict = {}
        merged = port.merge_oplus_my_partitions(self.work, stats)
        self.assertEqual(merged, ["my_product"])
        self.assertTrue((self.work / "system" / "system" / "my_product" / "etc" / "feature.xml").exists())
        self.assertTrue((self.work / "system" / "my_product").is_symlink())
        prod_txt = (self.work / "product" / "etc" / "build.prop").read_text(encoding="utf-8")
        self.assertIn("ro.oplus.display.rc=1", prod_txt)
        self.assertNotIn("ro.product.name=CPH2605", prod_txt)

        extra_fs, extra_fc = port.load_oplus_my_metadata(self.work, merged)
        self.assertEqual(extra_fs["system/my_product/etc/feature.xml"], "0 0 0644")
        self.assertEqual(extra_fc["system/my_product/etc/feature.xml"], "u:object_r:my_product_file:s0")

    def test_props_and_rc(self) -> None:
        stats: dict = {}
        port.patch_props(self.work, stats, performance_build=True)
        port.patch_kernel510_init_shims(self.work, REPO_DIR, stats)
        port.patch_vintf_vndk31(self.work, stats)
        prod_txt = (self.work / "product" / "etc" / "build.prop").read_text(encoding="utf-8")
        self.assertIn("ro.hwui.use_vulkan=true", prod_txt)
        self.assertIn("debug.renderengine.blur_algorithm=kawase", prod_txt)
        self.assertIn("ro.debuggable=0", prod_txt)
        self.assertTrue((self.work / "system" / "system" / "etc" / "init" / "init.x6833b_oxygenos15.rc").exists())
        self.assertIn("<version>31</version>", (self.work / "system_ext" / "etc" / "vintf" / "manifest.xml").read_text())

        rc_bytes = (REPO_DIR / "patches" / "init.x6833b_oxygenos15.rc").read_bytes()
        self.assertNotIn(b"\r\n", rc_bytes)
        self.assertIn(b"write /sys/block/sda/queue/scheduler none", rc_bytes)
        self.assertNotIn(b"latch_unsignaled 1", rc_bytes)


if __name__ == "__main__":
    unittest.main()
