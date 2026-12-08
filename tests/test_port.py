import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch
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
        (self.work / "my_product" / "build.prop").write_text(
            "ro.oplus.display.rc=1\nro.product.name=CPH2605\n"
            "ro.vendor.mtk_protocol1_rat_config=N/Lf/Lt/W/G\nro.mediatek.platform=MT6833\n"
            "ro.sf.lcd_density=480\ndebug.sf.latch_unsignaled=1\nro.oplus.audio.aidl_volume=true\n",
            encoding="utf-8",
        )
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
        self.assertTrue((self.work / "system" / "my_product" / "etc" / "feature.xml").exists())
        self.assertTrue((self.work / "system" / "my_product").is_dir())
        self.assertFalse((self.work / "system" / "my_product").is_symlink())
        prod_txt = (self.work / "product" / "etc" / "build.prop").read_text(encoding="utf-8")
        self.assertIn("ro.oplus.display.rc=1", prod_txt)
        self.assertNotIn("ro.product.name=CPH2605", prod_txt)
        for bad in ("mtk_protocol1_rat_config", "ro.mediatek.platform", "aidl_volume", "latch_unsignaled"):
            self.assertNotIn(bad, prod_txt)
        my_txt = (self.work / "system" / "my_product" / "build.prop").read_text(encoding="utf-8")
        live = [ln for ln in my_txt.splitlines() if ln and not ln.startswith("#")]
        self.assertEqual(live, ["ro.oplus.display.rc=1"])
        self.assertEqual(stats["my_build_prop_keys_neutralized"], 6)

        extra_fs, extra_fc = port.load_oplus_my_metadata(self.work, merged)
        self.assertEqual(extra_fs["my_product/etc/feature.xml"], "0 0 0644")
        self.assertEqual(extra_fc["my_product/etc/feature.xml"], "u:object_r:my_product_file:s0")

    def test_vndk31_apex_sdk(self) -> None:
        fake_apex = self.work / "com.android.vndk.v31.apex"
        with zipfile.ZipFile(fake_apex, "w") as zf:
            zf.writestr("AndroidManifest.xml", b"manifest")
            zf.writestr("apex_manifest.pb", b"manifest")
            zf.writestr("apex_payload.img", b"payload")
        installed = self.work / "system_ext" / "apex" / fake_apex.name
        stats: dict = {}
        with patch.object(port.subprocess, "check_output") as badging:
            badging.return_value = "package: name='com.android.vndk.v31'\nminSdkVersion:'36'\n"
            with self.assertRaisesRegex(RuntimeError, "requires SDK 36"):
                port.patch_vintf_vndk31(self.work, fake_apex, stats)
            self.assertFalse(installed.exists())
            badging.return_value = "package: name='com.android.vndk.v31'\nminSdkVersion:'35'\n"
            port.patch_vintf_vndk31(self.work, fake_apex, stats)
            self.assertTrue(installed.exists())
            self.assertEqual(stats["vndk31_apex_min_sdk"], 35)
            self.assertTrue(stats["vndk31_apex_injected"])
            badging.return_value = "package: name='com.android.vndk.v31'\nminSdkVersion:'36'\n"
            with self.assertRaisesRegex(RuntimeError, "requires SDK 36"):
                port.patch_vintf_vndk31(self.work, None, stats)
        manifest = self.work / "system_ext" / "etc" / "vintf" / "manifest.xml"
        self.assertEqual(manifest.read_text(encoding="utf-8").count("<version>31</version>"), 1)

    def test_props_and_rc(self) -> None:
        stats: dict = {}
        port.patch_props(self.work, stats, performance_build=True)
        port.patch_kernel510_init_shims(self.work, REPO_DIR, stats)
        prod_txt = (self.work / "product" / "etc" / "build.prop").read_text(encoding="utf-8")
        self.assertIn("ro.hwui.use_vulkan=true", prod_txt)
        self.assertIn("debug.renderengine.blur_algorithm=kawase", prod_txt)
        self.assertIn("ro.debuggable=0", prod_txt)
        self.assertIn("ro.control_privapp_permissions=log", prod_txt)
        self.assertTrue((self.work / "system" / "system" / "etc" / "init" / "init.x6833b_oxygenos15.rc").exists())

        rc_bytes = (REPO_DIR / "patches" / "init.x6833b_oxygenos15.rc").read_bytes()
        self.assertNotIn(b"\r\n", rc_bytes)
        self.assertIn(b"write /sys/block/sda/queue/scheduler none", rc_bytes)
        self.assertIn(b"restorecon /data/media/0", rc_bytes)
        self.assertIn(b"rmdir /data/media/0", rc_bytes)
        self.assertNotIn(b"latch_unsignaled 1", rc_bytes)

    def test_selinux_genfscon_dedup_and_fc_escape(self) -> None:
        sext = self.work / "system_ext" / "etc" / "selinux" / "system_ext_sepolicy.cil"
        sext.parent.mkdir(parents=True)
        sext.write_text(
            '(genfscon proc "/fg_info/fg_uids" (u object_r oplus_fg_uid_proc ((s0) (s0))))\n'
            '(genfscon proc "/oplus_custom_node" (u object_r oplus_node ((s0) (s0))))\n',
            encoding="utf-8",
        )
        plat = self.work / "system" / "system" / "etc" / "selinux" / "plat_sepolicy.cil"
        plat.parent.mkdir(parents=True)
        plat.write_text(
            '(genfscon fuseblk "/" (u object_r fuseblk ((s0) (s0))))\n'
            '(genfscon proc "/cpu/alignment" (u object_r proc_cpu_alignment ((s0) (s0))))\n',
            encoding="utf-8",
        )
        stats: dict = {}
        port.patch_selinux_genfscon_conflicts(self.work, REPO_DIR, stats)
        self.assertNotIn("/fg_info/fg_uids", sext.read_text(encoding="utf-8"))
        self.assertIn("/oplus_custom_node", sext.read_text(encoding="utf-8"))
        self.assertEqual(plat.read_text(encoding="utf-8").strip(), "")
        self.assertEqual(len(stats["selinux_genfscon_conflicts_removed"]), 3)
        self.assertEqual(port.escape_fc_path("system/my_stock/priv-app/Foo.apk"), "system/my_stock/priv-app/Foo\\.apk")

    def test_sanitize_selinux_contexts_and_rc(self) -> None:
        plat = self.work / "system" / "system" / "etc" / "selinux" / "plat_sepolicy.cil"
        plat.parent.mkdir(parents=True, exist_ok=True)
        plat.write_text(
            "(type exported_default_prop)\n"
            "(type app_data_file)\n"
            "(type system_file)\n"
            "(type dumpstate)\n",
            encoding="utf-8",
        )
        sext_dir = self.work / "system_ext" / "etc" / "selinux"
        sext_dir.mkdir(parents=True, exist_ok=True)
        (sext_dir / "system_ext_sepolicy.cil").write_text(
            "(type opluscamera_app)\n"
            "(type oplus_fingerprint_prop)\n",
            encoding="utf-8",
        )
        pc = sext_dir / "system_ext_property_contexts"
        pc.write_text(
            "ro.vendor.dolby.model u:object_r:vendor_oplus_prop:s0\n"
            "vendor.oplus.quit.atm u:object_r:vendor_engineer_prop:s0\n"
            "gf.debug.dump_data u:object_r:oplus_fingerprint_prop:s0\n",
            encoding="utf-8",
        )
        seapp = sext_dir / "system_ext_seapp_contexts"
        seapp.write_text(
            "user=_app seinfo=opluscamera_app name=com.oplus.camera domain=opluscamera_app type=opluscamera_app_data_file\n",
            encoding="utf-8",
        )
        rc = self.work / "system_ext" / "etc" / "init" / "init.oplus.debug.rc"
        rc.parent.mkdir(parents=True, exist_ok=True)
        rc.write_text(
            "service nativedump /system/system_ext/bin/autochmod.sh\n"
            "    seclabel u:r:nativedump:s0\n"
            "service dump_wm /system/system_ext/bin/autochmod.sh\n"
            "    seclabel u:r:dumpstate:s0\n",
            encoding="utf-8",
        )
        stats: dict = {}
        defined = port.sanitize_selinux_contexts_and_rc(self.work, REPO_DIR, stats)
        self.assertIn("oplus_fingerprint_prop", defined)
        pc_txt = pc.read_text(encoding="utf-8")
        self.assertNotIn("vendor_oplus_prop", pc_txt)
        self.assertNotIn("vendor_engineer_prop", pc_txt)
        self.assertIn("ro.vendor.dolby.model u:object_r:exported_default_prop:s0", pc_txt)
        self.assertIn("gf.debug.dump_data u:object_r:oplus_fingerprint_prop:s0", pc_txt)
        self.assertEqual(len(stats["selinux_property_contexts_remapped"]), 2)
        seapp_txt = seapp.read_text(encoding="utf-8")
        self.assertIn("domain=opluscamera_app type=app_data_file", seapp_txt)
        self.assertEqual(len(stats["selinux_seapp_contexts_remapped"]), 1)
        rc_txt = rc.read_text(encoding="utf-8")
        self.assertIn("# [X6833B-port] removed undefined seclabel u:r:nativedump:s0", rc_txt)
        self.assertIn("seclabel u:r:dumpstate:s0", rc_txt)
        self.assertEqual(len(stats["rc_undefined_seclabels_removed"]), 1)

    def test_services_backlight_smali_patches(self) -> None:
        import patch_services_backlight as psb

        sample_ld = (
            ".method private loadDisplayDeviceConfig()V\n"
            "    .locals 7\n"
            "    iget-object v1, p0, Lcom/android/server/display/LocalDisplayAdapter$LocalDisplayDevice;->mBacklightAdapter:Lcom/android/server/display/LocalDisplayAdapter$BacklightAdapter;\n"
            "    const/4 v2, 0x1\n"
            "    invoke-virtual {v1, v2}, Lcom/android/server/display/LocalDisplayAdapter$BacklightAdapter;->setForceSurfaceControl(Z)V\n"
            "    return-void\n"
            ".end method\n"
        )
        patched_ld = psb.patch_local_display_device_smali(sample_ld)
        self.assertIn("const/4 v2, 0x0", patched_ld)
        self.assertNotIn("const/4 v2, 0x1", patched_ld)

        sample_li = (
            ".method public setBrightness(FI)V\n"
            "    .locals 3\n"
            "    iget-object v1, p0, Lcom/android/server/lights/LightsService$LightImpl;->mHwLight:Landroid/hardware/light/HwLight;\n"
            "    iget v1, v1, Landroid/hardware/light/HwLight;->id:I\n"
            "    float-to-int v2, p1\n"
            "    invoke-interface {v0, v1, v2, p2}, Lcom/android/server/lights/ILightsServiceExt;->onSetLight(III)V\n"
            "    return-void\n"
            ".end method\n"
        )
        patched_li = psb.patch_light_impl_smali(sample_li)
        self.assertIn(".locals 5", patched_li)
        self.assertIn("const v2, 0x43ff0000", patched_li)
        self.assertIn("const/high16 v2, -0x1000000", patched_li)
        self.assertIn("invoke-interface {v0, v1, v2, p2}, Lcom/android/server/lights/ILightsServiceExt;->onSetLight(III)V", patched_li)

    def test_power_button_and_lcd_overlay_config(self) -> None:
        cfg = (REPO_DIR / "overlays" / "X6833BFrameworkResOverlay" / "res" / "values" / "config.xml").read_text(encoding="utf-8")
        self.assertIn('<bool name="config_animateScreenLights">false</bool>', cfg)
        self.assertIn('<bool name="config_dozeAfterScreenOffByDefault">false</bool>', cfg)
        self.assertIn('<bool name="config_supportLongPressPowerWhenNonInteractive">false</bool>', cfg)
        self.assertIn('<integer name="config_longPressOnPowerBehavior">1</integer>', cfg)
        self.assertIn('<integer name="config_doublePressOnPowerBehavior">0</integer>', cfg)

    def test_merge_my_product_overlay_and_xml_fix(self) -> None:
        ovl_perm = self.work / "system" / "my_product" / "product_overlay" / "etc" / "permissions"
        ovl_fw = self.work / "system" / "my_product" / "product_overlay" / "framework"
        ovl_perm.mkdir(parents=True)
        ovl_fw.mkdir(parents=True)
        (ovl_perm / "com.oplus.camera.unit.sdk_product.xml").write_text(
            '<? xml version = "1.0" encoding = "utf-8" ?>\n<permissions><library name="com.oplus.camera.unit.sdk" file="/product/framework/com.oplus.camera.unit.sdk.jar"/></permissions>\n',
            encoding="utf-8",
        )
        (ovl_fw / "com.oplus.camera.unit.sdk.jar").write_bytes(b"PK\x03\x04FAKEJAR")
        stats: dict = {}
        cnt = port.merge_my_product_overlay(self.work, stats)
        self.assertGreaterEqual(cnt, 2)
        dst_xml = self.work / "product" / "etc" / "permissions" / "com.oplus.camera.unit.sdk_product.xml"
        dst_jar = self.work / "product" / "framework" / "com.oplus.camera.unit.sdk.jar"
        self.assertTrue(dst_xml.is_file())
        self.assertTrue(dst_jar.is_file())
        self.assertTrue(dst_xml.read_text(encoding="utf-8").startswith("<?xml "))
        self.assertEqual(stats["my_product_overlay_xml_fixed"], ["com.oplus.camera.unit.sdk_product.xml"])

    def test_patch_inputflinger_saupwk_synthetic_elf(self) -> None:
        import struct
        import patch_inputflinger_saupwk as pis

        # Build minimal valid AArch64 ELF64 with PT_LOAD, .shstrtab, .dynstr, .dynsym, and two funcs
        buf = bytearray(0x2000)
        # ELF header: magic, 64-bit, LE, ver 1, EM_AARCH64=183, phoff=0x40, shoff=0x1000
        buf[0:16] = b"\x7fELF\x02\x01\x01" + b"\x00" * 9
        struct.pack_into("<HHIQQQIHHHHHH", buf, 16, 3, 183, 1, 0, 0x40, 0x1000, 0, 64, 56, 1, 64, 4, 1)
        # PT_LOAD mapping vaddr 0..0x2000 -> file 0..0x2000
        struct.pack_into("<IIQQQQQQ", buf, 0x40, 1, 5, 0, 0, 0, 0x2000, 0x2000, 0x1000)
        # Function prologues at 0x200 & 0x220
        struct.pack_into("<I", buf, 0x200, 0xD101C3FF)
        struct.pack_into("<I", buf, 0x220, 0xA9BB7BFD)
        shstr = b"\x00.shstrtab\x00.dynstr\x00.dynsym\x00"
        buf[0x400 : 0x400 + len(shstr)] = shstr
        dynstr = b"\x00_ZN7android16saupwkProcessKeyEib\x00_ZN7android12saupwkIMInitEv\x00"
        buf[0x500 : 0x500 + len(dynstr)] = dynstr
        # .dynsym at 0x600: null + 2 STT_FUNC entries (st_info=0x12)
        off1 = dynstr.index(b"_ZN7android16saupwkProcessKeyEib")
        off2 = dynstr.index(b"_ZN7android12saupwkIMInitEv")
        struct.pack_into("<IBBHQQ", buf, 0x600 + 24, off1, 0x12, 0, 1, 0x200, 0x10)
        struct.pack_into("<IBBHQQ", buf, 0x600 + 48, off2, 0x12, 0, 1, 0x220, 0x10)
        # Section headers at 0x1000: 0=NULL, 1=.shstrtab, 2=.dynstr, 3=.dynsym (sh_link=2)
        struct.pack_into("<IIQQQQIIQQ", buf, 0x1000 + 64, 1, 3, 0, 0, 0x400, len(shstr), 0, 0, 1, 0)
        struct.pack_into("<IIQQQQIIQQ", buf, 0x1000 + 128, 11, 3, 0, 0, 0x500, len(dynstr), 0, 0, 1, 0)
        struct.pack_into("<IIQQQQIIQQ", buf, 0x1000 + 192, 19, 11, 0, 0, 0x600, 72, 2, 0, 8, 24)

        lib = self.work / "lib_inputflingerEx.so"
        lib.write_bytes(bytes(buf))
        patched = pis.patch_inputflinger_ex(lib)
        self.assertEqual(len(patched), 2)
        out = lib.read_bytes()
        self.assertEqual(struct.unpack_from("<I", out, 0x200)[0], pis.AARCH64_RET)
        self.assertEqual(struct.unpack_from("<I", out, 0x220)[0], pis.AARCH64_RET)
        # Idempotent on second run
        self.assertEqual(pis.patch_inputflinger_ex(lib), [])


if __name__ == "__main__":
    unittest.main()
