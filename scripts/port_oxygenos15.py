#!/usr/bin/env python3
"""OxygenOS 15 Global (OnePlus Nord N30 SE CPH2605 / Android 15) -> Infinix Note 30 (X6833B) Porting Engine.

Adapts OnePlus Nord N30 SE's OxygenOS 15 Global OTA (twin 2xA76 + 6xA55 + Mali-G57 MC2 + 1080p IPS LCD
+ Side FP!) for Infinix Note 30 (X6833B / Helio G99 MT6789 / Android 12 VNDK 31 vendor / Linux 5.10):
  1. Trims optional preloaded third-party sponsor/del-app APKs to keep super comfortably inside 7.6 GiB.
  2. Merges all OPlus my_* partitions (my_product, my_stock, my_heytap, my_region, my_carrier, my_bigball,
     my_manifest, my_engineering, my_preload, my_company) into system/system/my_<name> with root symlinks
     /my_<name> -> /system/my_<name>, preserving original UID/GID/mode/caps/SELinux metadata & merging
     non-conflicting OPlus build.prop flags into product/etc/build.prop.
  3. Patches build.props for X6833B (460dpi, Skia Vulkan HWUI, single-pass Kawase blur, 120Hz SF pacing,
     VNDK 31, 12-bit LCD backlight optimization, early ADB).
  4. Applies Linux 5.10 BPF/apexd init shims & installs Helio G99 Champion 120Hz init.x6833b_oxygenos15.rc.
  5. Registers VNDK 31 in system_ext VINTF manifest.
  6. Checks libutils.so for epoll_pwait2 (skips cleanly if A15 doesn't use it) & patches HWC 2.3 libsurfaceflinger.so.
  7. Compiles & installs signed X6833BFrameworkResOverlay.apk (12-bit IPS LCD backlight + auto-brightness).
  8. Reconciles EROFS fs_config & file_contexts (including merged my_* metadata) for mkfs.erofs repacking.
"""

import argparse
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from patch_inputflinger_saupwk import patch_inputflinger_ex
from patch_libutils_epoll import patch_libutils
from patch_surfaceflinger_hwc import patch_surfaceflinger

OPLUS_MY_PARTS = (
    "my_product",
    "my_stock",
    "my_heytap",
    "my_region",
    "my_carrier",
    "my_bigball",
    "my_manifest",
    "my_engineering",
    "my_preload",
    "my_company",
)
VNDK31_PACKAGE = "com.android.vndk.v31"
OXYGENOS15_SDK = 35


def log(msg: str) -> None:
    print(f"[port_oxygenos15] {msg}", flush=True)


def load_lines(path: Path) -> list[str]:
    if not path.exists():
        return []
    return path.read_text(encoding="utf-8", errors="replace").splitlines()


def write_lines(path: Path, lines: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def comment_props(prop_path: Path, patterns: list[str]) -> int:
    if not prop_path.exists():
        return 0
    lines = load_lines(prop_path)
    out = []
    changed = 0
    compiled = [re.compile(rf"^\s*({p})\s*=") for p in patterns]
    for line in lines:
        if any(rx.match(line) for rx in compiled):
            out.append(f"# [X6833B-port] {line}")
            changed += 1
        else:
            out.append(line)
    if changed:
        write_lines(prop_path, out)
    return changed


def set_props(prop_path: Path, updates: dict[str, str]) -> int:
    if not prop_path.exists():
        prop_path.parent.mkdir(parents=True, exist_ok=True)
        lines = []
    else:
        lines = load_lines(prop_path)
    seen = set()
    out = []
    for line in lines:
        m = re.match(r"^\s*([^#=\s]+)\s*=", line)
        if m and m.group(1) in updates:
            k = m.group(1)
            out.append(f"{k}={updates[k]}")
            seen.add(k)
        else:
            out.append(line)
    missing = [f"{k}={v}" for k, v in updates.items() if k not in seen]
    if missing:
        out.append("")
        out.append("# Added by OxygenOS 15 X6833B port pipeline")
        out.extend(missing)
    write_lines(prop_path, out)
    return len(updates)


def copy_tree_merge(src: Path, dst: Path) -> int:
    count = 0
    if not src.exists():
        return 0
    dst.mkdir(parents=True, exist_ok=True)
    for root, dirs, files in os.walk(src, followlinks=False):
        rel = Path(root).relative_to(src)
        target_dir = dst / rel
        if not target_dir.exists():
            target_dir.mkdir(parents=True, exist_ok=True)
            count += 1
        for d in dirs:
            sp = Path(root) / d
            dp = target_dir / d
            if sp.is_symlink():
                if dp.exists() or dp.is_symlink():
                    if dp.is_dir() and not dp.is_symlink():
                        shutil.rmtree(dp)
                    else:
                        dp.unlink()
                os.symlink(os.readlink(sp), dp)
                count += 1
        for f in files:
            sp = Path(root) / f
            dp = target_dir / f
            if dp.exists() or dp.is_symlink():
                if dp.is_dir() and not dp.is_symlink():
                    shutil.rmtree(dp)
                else:
                    dp.unlink()
            if sp.is_symlink():
                os.symlink(os.readlink(sp), dp)
            else:
                shutil.copy2(sp, dp)
            count += 1
    return count


def apply_debloat(work_dir: Path, debloat_file: Path, stats: dict) -> None:
    if not debloat_file.exists():
        return
    removed = 0
    bytes_freed = 0
    for raw in load_lines(debloat_file):
        pat = raw.strip()
        if not pat or pat.startswith("#"):
            continue
        for m in glob.glob(str(work_dir / pat)):
            p = Path(m)
            if not (p.exists() or p.is_symlink()):
                continue
            if p.is_dir() and not p.is_symlink():
                for sub in p.rglob("*"):
                    if sub.is_file() and not sub.is_symlink():
                        bytes_freed += sub.stat().st_size
                shutil.rmtree(p)
            else:
                if p.is_file() and not p.is_symlink():
                    bytes_freed += p.stat().st_size
                p.unlink()
            removed += 1
    log(f"Debloat removed {removed} targets, freed {bytes_freed / 1048576:.1f} MiB")
    stats["debloat_removed"] = removed
    stats["debloat_freed_mib"] = round(bytes_freed / 1048576, 1)


# Donor CPH2605 (MT6833 5G) keys that must NEVER override X6833B (MT6789 4G) stock vendor/odm values.
# Verified live on r4: ro.vendor.mtk_protocol1_rat_config/ps1_rat=N/Lf/Lt/W/G (stock: Lf/Lt/W/G),
# ro.mediatek.platform=MT6833, ro.vendor.build.fingerprint=OnePlus/CPH2605/..., aidl_volume=true.
OPLUS_CONFLICT_PROP_PREFIXES = (
    "ro.product.",
    "ro.build.fingerprint",
    "ro.build.product",
    "ro.sf.lcd_density",
    "ro.surface_flinger.",
    "ro.hwui.",
    "debug.sf.",
    "debug.hwui.",
    "debug.renderengine.",
    "dalvik.vm.",
    "ro.adb.secure",
    "ro.debuggable",
    "ro.vndk.",
    "ro.zygote",
    "ro.control_privapp_permissions",
    "ro.vendor.",
    "ro.odm.",
    "ro.bootimage.",
    "ro.mediatek.",
    "persist.vendor.",
    "vendor.",
    "ro.telephony.",
    "persist.radio.",
    "ro.oplus.radio.",
    "ro.oplus.audio.aidl_volume",
    "persist.oplus.display.vrr",
    "persist.sys.enable_mtk_scp_dump",
)


def sanitize_my_build_prop(prop_path: Path) -> int:
    """Comment out donor keys in a merged /my_*/build.prop that conflict with X6833B vendor."""
    lines = load_lines(prop_path)
    changed = 0
    out: list[str] = []
    for ln in lines:
        s = ln.strip()
        if s and not s.startswith("#") and "=" in s and s.startswith(OPLUS_CONFLICT_PROP_PREFIXES):
            out.append(f"# X6833B-disabled: {s}")
            changed += 1
        else:
            out.append(ln)
    if changed:
        write_lines(prop_path, out)
    return changed


def merge_oplus_my_partitions(work_dir: Path, stats: dict) -> list[str]:
    """Merge OPlus my_* partitions directly into system/my_* (real root /my_* directories).

    Must be real directories at /my_* (NOT symlinks to /system/my_*) because Zygote's
    FileDescriptorInfo::CreateFromFd resolves /proc/self/fd/* symlinks and allowlists
    /my_bigball/overlay, /my_product/overlay, etc. — rejecting /system/my_bigball/overlay!
    """
    sys_root = work_dir / "system"
    prod_prop = work_dir / "product" / "etc" / "build.prop"
    merged_parts: list[str] = []
    merged_props: list[str] = []
    sanitized_props = 0

    skip_prop_prefixes = OPLUS_CONFLICT_PROP_PREFIXES

    for my_name in OPLUS_MY_PARTS:
        src = work_dir / my_name
        if not src.exists():
            continue
        dst = sys_root / my_name
        if dst.is_symlink():
            dst.unlink()
        n = copy_tree_merge(src, dst)
        # OPlus init may load /my_*/build.prop directly: neutralize donor CPH2605/MT6833 keys there too
        for merged_prop in (dst / "build.prop", dst / "etc" / "build.prop"):
            if merged_prop.exists():
                sanitized_props += sanitize_my_build_prop(merged_prop)

        # Collect safe OPlus props from my_<name>/build.prop or my_<name>/etc/build.prop
        for cand in (src / "build.prop", src / "etc" / "build.prop"):
            if cand.exists():
                for ln in load_lines(cand):
                    s = ln.strip()
                    if not s or s.startswith("#") or "=" not in s:
                        continue
                    if s.startswith(skip_prop_prefixes):
                        continue
                    merged_props.append(s)

        shutil.rmtree(src)
        merged_parts.append(my_name)
        log(f"  merged {my_name} -> system/{my_name} (/{my_name} real root dir, {n} entries)")

    if merged_props and prod_prop.exists():
        # Deduplicate keeping last value per key
        dedup: dict[str, str] = {}
        for ln in merged_props:
            k, v = ln.split("=", 1)
            dedup[k.strip()] = v.strip()
        lines = load_lines(prod_prop)
        existing_keys = {
            ln.split("=", 1)[0].strip()
            for ln in lines
            if ln.strip() and not ln.strip().startswith("#") and "=" in ln
        }
        to_add = [f"{k}={v}" for k, v in dedup.items() if k not in existing_keys]
        if to_add:
            lines.append("")
            lines.append("# Merged non-conflicting OPlus my_* properties")
            lines.extend(to_add)
            write_lines(prod_prop, lines)
            log(f"  appended {len(to_add)} unique OPlus my_* props into product/etc/build.prop")

    stats["merged_my_partitions"] = merged_parts
    stats["my_build_prop_keys_neutralized"] = sanitized_props
    return merged_parts


def patch_props(work_dir: Path, stats: dict, *, performance_build: bool = True) -> None:
    sys_prop = work_dir / "system" / "system" / "build.prop"
    prod_prop = work_dir / "product" / "etc" / "build.prop"
    sext_prop = work_dir / "system_ext" / "etc" / "build.prop"

    drop_patterns = [
        r"ro\.vendor\.radio\.5g",
        r"persist\.vendor\.vonr_setting_support",
        r"vendor\.zram\.disable",
        r"persist\.vendor\.mdlog\.need_dump",
        r"persist\.vendor\.MB\.wifisalog",
        r"tango\.enabled",
        r"tango\.debug",
    ]
    c_total = comment_props(sys_prop, drop_patterns) + comment_props(prod_prop, drop_patterns) + comment_props(sext_prop, drop_patterns)

    sys_updates = {
        "ro.product.system.brand": "Infinix",
        "ro.product.system.manufacturer": "INFINIX",
        "ro.product.system.device": "Infinix-X6833B",
        "ro.product.system.model": "Infinix NOTE 30",
        "ro.product.system.name": "X6833B-GL",
        "ro.sf.lcd_density": "460",
        "ro.treble.enabled": "true",
        "ro.adb.secure": "0",
        "ro.debuggable": "0" if performance_build else "1",
        "ro.secure": "1",
        "persist.sys.usb.config": "mtp,adb",
        "ro.control_privapp_permissions": "log",
        "ro.vndk.version": "31",
        "ro.product.vndk.version": "31",
        "ro.vendor.transsion.backlight_hal.optimization": "1",
        # Mali-G57 MC2 native Skia Vulkan HWUI + SkiaGL RenderEngine with single-pass Kawase blur
        "ro.hwui.use_vulkan": "true",
        "debug.hwui.renderer": "skiavk",
        "debug.renderengine.backend": "skiagl",
        "debug.renderengine.blur_algorithm": "kawase",
        # Champion Helio G99 120Hz SurfaceFlinger pacing + 2ms HWC min duration
        "vendor.debug.sf.hwc.min.duration": "2000000",
        "debug.sf.high_fps.hwc.min.duration": "2000000",
        "debug.sf.hwc.min.duration": "2000000",
        "debug.sf.late.app.duration": "11100000",
        "debug.sf.late.sf.duration": "13800000",
        "debug.sf.early.app.duration": "11100000",
        "debug.sf.early.sf.duration": "15600000",
        "debug.sf.earlyGl.app.duration": "11100000",
        "debug.sf.earlyGl.sf.duration": "16600000",
        "debug.sf.high_fps.early.app.duration": "11100000",
        "debug.sf.high_fps.early.sf.duration": "15600000",
        "debug.sf.high_fps.earlyGl.app.duration": "11100000",
        "debug.sf.high_fps.earlyGl.sf.duration": "16600000",
        "debug.sf.high_fps.late.app.duration": "11100000",
        "debug.sf.high_fps.late.sf.duration": "13800000",
        "debug.sf.default_idle_timer_ms": "1100",
        "debug.sf.set_idle_timer_ms": "1100",
        "debug.sf.enable_gl_backpressure": "0",
        "debug.hwui.initialize_gl_always": "1",
        "ro.surface_flinger.max_frame_buffer_acquired_buffers": "4",
        "ro.surface_flinger.has_wide_color_display": "false",
        "ro.surface_flinger.enable_frame_rate_override": "false",
        "ro.surface_flinger.supports_background_blur": "1",
        "ro.surface_flinger.uclamp.min": "350",
        "ro.surface_flinger.set_touch_timer_ms": "1100",
        "ro.surface_flinger.game_default_frame_rate_override": "120",
        "vendor.debug.sf.cpupolicy": "0",
        # LMK PSI responsiveness
        "ro.lmk.psi_complete_stall_ms": "50",
        "ro.lmk.psi_partial_stall_ms": "70",
        "ro.lmk.thrashing_limit": "30",
        "ro.lmk.thrashing_limit_decay": "2",
        "ro.lmk.swap_free_low_percentage": "30",
        "ro.lmk.swap_compression_ratio": "3",
        # USAP pool + LITTLE-core dex2oat
        "dalvik.vm.usap_pool_enabled": "true",
        "dalvik.vm.usap_pool_size_max": "3",
        "dalvik.vm.usap_pool_size_min": "1",
        "dalvik.vm.usap_refill_threshold": "1",
        "persist.device_config.runtime_native.usap_pool_enabled": "true",
        "dalvik.vm.dex2oat-threads": "4",
        "dalvik.vm.background-dex2oat-threads": "2",
        "dalvik.vm.boot-dex2oat-threads": "4",
        "dalvik.vm.dex2oat-cpu-set": "0,1,2,3,4,5",
        "dalvik.vm.background-dex2oat-cpu-set": "0,1,2,3",
        "persist.dalvik.vm.dex2oat-threads": "4",
        "persist.vendor.mdlog.need_dump": "0",
        "persist.vendor.MB.wifisalog": "0",
        "persist.debug.perfetto.persistent_sysui_tracing_for_bugreport": "0",
        "persist.traced.enable": "0",
        "persist.debug.dalvik.vm.jdwp.enabled": "0",
    }
    set_props(sys_prop, sys_updates)

    prod_updates = {
        "ro.product.product.brand": "Infinix",
        "ro.product.product.manufacturer": "INFINIX",
        "ro.product.product.device": "Infinix-X6833B",
        "ro.product.product.model": "Infinix NOTE 30",
        "ro.sf.lcd_density": "460",
        # product/etc/build.prop is parsed AFTER /vendor/build.prop, so this beats stock 'enforce'
        "ro.control_privapp_permissions": "log",
    }
    for k, v in sys_updates.items():
        if k.startswith((
            "ro.surface_flinger.", "ro.lmk.", "ro.hwui.",
            "debug.sf.", "vendor.debug.sf.", "debug.hwui.",
            "debug.renderengine.", "dalvik.vm.",
        )) or k in {
            "persist.device_config.runtime_native.usap_pool_enabled",
            "ro.debuggable",
            "ro.vendor.transsion.backlight_hal.optimization",
        }:
            prod_updates[k] = v
    set_props(prod_prop, prod_updates)

    if sext_prop.exists():
        set_props(sext_prop, {
            "ro.product.system_ext.device": "Infinix-X6833B",
            "ro.product.system_ext.model": "Infinix NOTE 30",
        })

    stats["build_profile"] = "performance" if performance_build else "debug"
    stats["props_commented"] = c_total
    log(f"Patched build.props (commented {c_total} donor props)")


def patch_kernel510_init_shims(work_dir: Path, repo_dir: Path, stats: dict) -> None:
    rc_candidates: list[Path] = []
    for base in (work_dir / "system" / "system" / "etc" / "init", work_dir / "system_ext" / "etc" / "init"):
        if base.exists():
            for p in sorted(base.glob("*.rc")):
                if "bpf" in p.name.lower() or p.name == "apexd.rc":
                    rc_candidates.append(p)

    patched_rcs: list[str] = []
    for rc in rc_candidates:
        txt = rc.read_text(encoding="utf-8", errors="replace")
        orig = txt
        txt = re.sub(r"^\s*reboot_on_failure\b.*$", "    # [X6833B-5.10] disabled reboot_on_failure", txt, flags=re.M)
        if "bpf" in rc.name.lower():
            txt = re.sub(r"^\s*critical\b.*$", "    # [X6833B-5.10] disabled critical", txt, flags=re.M)
            txt = re.sub(
                r"^(\s*)wait_for_prop\s+bpf\.progs_loaded\s+1\s*$",
                r"\1# [X6833B-5.10] non-blocking fallback on Linux 5.10\n\1setprop bpf.progs_loaded 1",
                txt,
                flags=re.M,
            )
        if txt != orig:
            rc.write_text(txt, encoding="utf-8")
            patched_rcs.append(rc.relative_to(work_dir).as_posix())

    init_dir = work_dir / "system" / "system" / "etc" / "init"
    rc_src = repo_dir / "patches" / "init.x6833b_oxygenos15.rc"
    if rc_src.exists() and init_dir.exists():
        shutil.copy2(rc_src, init_dir / "init.x6833b_oxygenos15.rc")
        patched_rcs.append("system/system/etc/init/init.x6833b_oxygenos15.rc(added)")

    log(f"Applied Linux 5.10 init shims: {patched_rcs}")
    stats["patched_init_rcs"] = patched_rcs


def validate_vndk31_apex(apex: Path, build_tools_dir: Path | None) -> int:
    with zipfile.ZipFile(apex) as archive:
        required = {"AndroidManifest.xml", "apex_manifest.pb", "apex_payload.img"}
        if not required.issubset(archive.namelist()):
            raise RuntimeError(f"{apex} is not an uncompressed VNDK APEX")

    aapt2_name = "aapt2.exe" if os.name == "nt" else "aapt2"
    aapt2 = str(build_tools_dir / aapt2_name) if build_tools_dir else aapt2_name
    badging = subprocess.check_output([aapt2, "dump", "badging", str(apex)], text=True, encoding="utf-8")
    package = re.search(r"^package: name='([^']+)'", badging, re.MULTILINE)
    if package is None or package[1] != VNDK31_PACKAGE:
        raise RuntimeError(f"{apex} must contain package {VNDK31_PACKAGE}")
    sdk = re.search(r"^(?:minSdkVersion|sdkVersion):'([0-9]+)'$", badging, re.MULTILINE)
    if sdk is None:
        raise RuntimeError(f"{apex} must declare a numeric minimum SDK")
    min_sdk = int(sdk[1])
    if min_sdk > OXYGENOS15_SDK:
        raise RuntimeError(f"{apex} requires SDK {min_sdk}; OxygenOS 15 uses SDK {OXYGENOS15_SDK}")
    return min_sdk


def patch_vintf_vndk31(
    work_dir: Path, vndk31_apex: Path | None, stats: dict, build_tools_dir: Path | None = None
) -> None:
    """Register VNDK 31 in system_ext VINTF manifest and inject com.android.vndk.v31.apex if missing.

    Stock X6833B (Android 12 vendor, ro.vndk.version=31) relies on /apex/com.android.vndk.v31 for
    vendor shared libraries (libbase, libcrypto, libhidlbase, libcutils, libutils). OxygenOS 15
    (CPH2605) does not bundle com.android.vndk.v31.apex in system_ext/apex/, which causes early-init
    linkerconfig to fail and leaves /linkerconfig/ld.config.txt empty (breaking logd/vold/keymint).
    """
    for rel in ("system_ext/etc/vintf/manifest.xml", "system/system/etc/vintf/manifest.xml"):
        manifest = work_dir / rel
        if manifest.exists():
            txt = manifest.read_text(encoding="utf-8", errors="replace")
            if "<version>31</version>" not in txt and "</manifest>" in txt:
                block = "    <vendor-ndk>\n        <version>31</version>\n    </vendor-ndk>\n</manifest>"
                manifest.write_text(txt.replace("</manifest>", block, 1), encoding="utf-8")
                log(f"Added VNDK 31 to {rel}")
                stats["vintf_vndk31_added"] = rel
                break

    destination = work_dir / "system_ext" / "apex" / f"{VNDK31_PACKAGE}.apex"
    system_apex = work_dir / "system" / "system" / "apex" / destination.name
    existing = [apex for apex in (destination, system_apex) if apex.exists()]
    if len(existing) > 1:
        raise RuntimeError(f"Multiple copies of {destination.name} in donor images")
    if existing:
        stats["vndk31_apex_min_sdk"] = validate_vndk31_apex(existing[0], build_tools_dir)
        stats["vndk31_apex_injected"] = "already_present"
        return

    if vndk31_apex is not None:
        if not vndk31_apex.exists():
            raise FileNotFoundError(f"Supplied --vndk31-apex not found: {vndk31_apex}")
        min_sdk = validate_vndk31_apex(vndk31_apex, build_tools_dir)
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(vndk31_apex, destination)
        log(f"Injected {destination.name} (minimum SDK {min_sdk}) into system_ext/apex/")
        stats["vndk31_apex_injected"] = True
        stats["vndk31_apex_bytes"] = destination.stat().st_size
        stats["vndk31_apex_min_sdk"] = min_sdk
    else:
        log("WARN: com.android.vndk.v31.apex missing and no --vndk31-apex supplied!")
        stats["vndk31_apex_injected"] = False


def patch_libutils_for_kernel510(work_dir: Path, stats: dict) -> None:
    patched: list[str] = []
    for rel in ("system/system/lib64/libutils.so", "system/system/lib/libutils.so"):
        lib = work_dir / rel
        if not lib.exists():
            continue
        if patch_libutils(lib):
            patched.append(rel)
        elif b"epoll_pwait2" in lib.read_bytes():
            raise RuntimeError(f"{rel} references epoll_pwait2 but lacks pollOnceNs!")
        else:
            log(f"INFO: {rel} does not use epoll_pwait2 on Android 15; no patch needed")
    stats["libutils_patched"] = patched


def patch_services_for_backlight(
    work_dir: Path,
    stats: dict,
    *,
    apktool_jar: Path | None = None,
    build_tools_dir: Path | None = None,
) -> None:
    """Patch OxygenOS 15 services.jar so X6833B IPS LCD backlight uses MediaTek Lights HAL."""
    services_jar = work_dir / "system" / "system" / "framework" / "services.jar"
    if not services_jar.is_file():
        log("WARN: system/system/framework/services.jar not found; skipping backlight patch")
        stats["services_backlight_patched"] = None
        return
    import patch_services_backlight

    res = patch_services_backlight.patch_services_jar(
        services_jar,
        apktool_jar=apktool_jar,
        build_tools_dir=build_tools_dir,
        cleanup_oat_and_fsv=True,
    )
    stats["services_backlight_patched"] = res
    log(
        f"Patched services.jar backlight ({res['dex_patched']}, aligned={res['aligned']}, "
        f"removed {len(res['removed_stale_artifacts'])} stale oat/fsv_meta files)"
    )


def patch_inputflinger_for_power_button(work_dir: Path, stats: dict) -> None:
    """Patch lib_inputflingerEx.so so physical Power button presses never block InputReader for 5-15s."""
    lib_path = work_dir / "system_ext" / "lib64" / "lib_inputflingerEx.so"
    if not lib_path.is_file():
        log("WARN: system_ext/lib64/lib_inputflingerEx.so not found; skipping saupwk patch")
        stats["inputflinger_saupwk_patched"] = None
        return
    patched = patch_inputflinger_ex(lib_path)
    stats["inputflinger_saupwk_patched"] = patched
    log(f"Patched system_ext/lib64/lib_inputflingerEx.so (eliminates 5-15s Power button hang): {patched}")


def merge_my_product_overlay(work_dir: Path, stats: dict) -> int:
    """Merge my_product/product_overlay/* into product/ so OplusCamera shared libraries register cleanly.

    On OxygenOS 15, /my_product/product_overlay/ holds com.oplus.camera.unit.sdk*.jar and
    etc/permissions/com.oplus.camera.unit.sdk_product.xml (expecting /product/framework/*.jar).
    Without merging it into /product/, com.oplus.camera crashes with NoClassDefFoundError on launch.
    """
    candidates = [
        work_dir / "system" / "my_product" / "product_overlay",
        work_dir / "my_product" / "product_overlay",
    ]
    src = next((p for p in candidates if p.is_dir()), None)
    if src is None:
        stats["my_product_overlay_merged"] = 0
        return 0
    dst = work_dir / "product"
    count = copy_tree_merge(src, dst)
    fixed_xmls: list[str] = []
    perm_dir = dst / "etc" / "permissions"
    if perm_dir.is_dir():
        for xml_file in sorted(perm_dir.glob("*.xml")):
            raw = xml_file.read_text(encoding="utf-8", errors="replace")
            fixed = re.sub(r"<\?\s+xml\b", "<?xml", raw, count=1)
            if fixed != raw:
                xml_file.write_text(fixed, encoding="utf-8")
                fixed_xmls.append(xml_file.name)
    stats["my_product_overlay_merged"] = count
    if fixed_xmls:
        stats["my_product_overlay_xml_fixed"] = fixed_xmls
    log(f"Merged my_product/product_overlay -> product/ ({count} entries, xml_fixed={fixed_xmls})")
    return count


def patch_surfaceflinger_for_hwc23(work_dir: Path, stats: dict) -> None:
    candidates = [
        work_dir / "system" / "system" / "lib64" / "libsurfaceflinger.so",
        work_dir / "system_ext" / "lib64" / "libsurfaceflinger.so",
    ]
    sf_lib = next((p for p in candidates if p.exists()), None)
    if sf_lib is None:
        log("WARN: libsurfaceflinger.so not found; skipping HWC 2.3 patch")
        stats["surfaceflinger_patched"] = None
        return
    if patch_surfaceflinger(sf_lib):
        rel = sf_lib.relative_to(work_dir).as_posix()
        log(f"Patched {rel} for HWC 2.3 getDisplayConnectionType")
        stats["surfaceflinger_patched"] = rel
    else:
        log(f"INFO: HidlComposer::getDisplayConnectionType not present in {sf_lib}; skipped")
        stats["surfaceflinger_patched"] = "not_needed"


def install_x6833b_overlays(work_dir: Path, repo_dir: Path, build_tools_dir: Path | None, stats: dict) -> None:
    overlays_dir = repo_dir / "overlays"
    framework_res = work_dir / "system" / "system" / "framework" / "framework-res.apk"
    out_dir = work_dir / "product" / "overlay"
    if not framework_res.exists():
        raise FileNotFoundError(f"framework-res.apk not found: {framework_res}")
    cmd = [
        sys.executable,
        str(repo_dir / "scripts" / "build_overlays.py"),
        "--overlays-dir", str(overlays_dir),
        "--framework-res", str(framework_res),
        "--out-dir", str(out_dir),
    ]
    if build_tools_dir:
        cmd.extend(["--tools-dir", str(build_tools_dir)])
    subprocess.run(cmd, check=True)
    apk = out_dir / "X6833BFrameworkResOverlay.apk"
    if not apk.exists():
        raise RuntimeError(f"Expected overlay missing: {apk}")
    log(f"Installed X6833B overlay: {apk.name}")
    stats["x6833b_overlays"] = [apk.name]


_ERE_SPECIAL = re.compile(r"([.\\+*?\[\]^$(){}|])")
_GENFSCON_RX = re.compile(r'^\s*\(genfscon\s+(\S+)\s+"?([^\s"]+)"?\s+')
_CIL_TYPE_RX = re.compile(r"\((?:type|typealias)\s+([^\s()]+)\)")
_OBJ_CTX_RX = re.compile(r"u:object_r:([^:\s]+):s0")
_SECLABEL_RX = re.compile(r"^(\s*)seclabel\s+u:r:([^:\s]+):s0\s*$")


def escape_fc_path(path: str) -> str:
    """Escape only POSIX ERE metacharacters for file_contexts (never '-' or '/')."""
    return _ERE_SPECIAL.sub(r"\\\1", path)


def unescape_fc_path(pat: str) -> str:
    return re.sub(r"\\(.)", r"\1", pat)


def is_valid_selinux_ctx(ctx: str) -> bool:
    c = ctx.strip()
    if not c or any(ch.isspace() for ch in c) or not c.startswith("u:object_r:"):
        return False
    low = c.lower()
    return "unlabeled" not in low and "<<none>>" not in low


def patch_selinux_genfscon_conflicts(work_dir: Path, repo_dir: Path, stats: dict) -> None:
    """Remove genfscon rules from system/system_ext/product/my_* CILs that collide with X6833B's vendor_sepolicy.cil.

    On X6833B (stock Android 12 vendor), init compiles platform + system_ext + product + vendor CILs
    with /system/bin/secilc. Conflicting (genfscon <fs> <path> ...) rules (e.g. /proc/fg_info/fg_uids,
    fuseblk /, /proc/cpu/alignment, /proc/sys/vm/watermark_*) abort secilc with exit 255 at 3.2s.
    """
    vendor_table = repo_dir / "config" / "x6833b_vendor_genfscon.txt"
    if not vendor_table.exists():
        log(f"WARN: {vendor_table} not found; skipping genfscon conflict cleanup")
        return

    vendor_keys: set[tuple[str, str]] = set()
    for ln in load_lines(vendor_table):
        s = ln.strip()
        if not s or s.startswith("#"):
            continue
        parts = s.split(None, 1)
        if len(parts) == 2:
            vendor_keys.add((parts[0], parts[1]))

    cil_candidates: list[Path] = [
        work_dir / "system_ext" / "etc" / "selinux" / "system_ext_sepolicy.cil",
        work_dir / "product" / "etc" / "selinux" / "product_sepolicy.cil",
        work_dir / "system" / "system" / "etc" / "selinux" / "plat_sepolicy.cil",
    ]
    plat_selinux = work_dir / "system" / "system" / "etc" / "selinux"
    if plat_selinux.exists():
        cil_candidates.extend(sorted(plat_selinux.glob("plat_sepolicy_genfs_*.cil")))
    for my_root in (work_dir / "system", work_dir / "system" / "system"):
        if my_root.exists():
            for my_dir in sorted(my_root.glob("my_*")):
                se_dir = my_dir / "etc" / "selinux"
                if se_dir.exists():
                    cil_candidates.extend(sorted(se_dir.glob("*.cil")))

    removed_entries: list[str] = []
    for cil in cil_candidates:
        if not cil.exists():
            continue
        lines = load_lines(cil)
        kept: list[str] = []
        file_removed = 0
        for ln in lines:
            m = _GENFSCON_RX.match(ln)
            if m and (m.group(1), m.group(2)) in vendor_keys:
                removed_entries.append(f"{cil.relative_to(work_dir).as_posix()}:{m.group(1)}:{m.group(2)}")
                file_removed += 1
                continue
            kept.append(ln)
        if file_removed:
            write_lines(cil, kept)
            log(f"Stripped {file_removed} vendor-conflicting genfscon rule(s) from {cil.relative_to(work_dir).as_posix()}")

    stats["selinux_genfscon_conflicts_removed"] = removed_entries


def collect_defined_selinux_types(work_dir: Path, repo_dir: Path) -> set[str]:
    """Collect all SELinux types & typealiases defined by donor CILs + X6833B stock vendor."""
    donor_cils = [
        work_dir / "system" / "system" / "etc" / "selinux" / "plat_sepolicy.cil",
        work_dir / "system" / "system" / "etc" / "selinux" / "mapping" / "31.0.cil",
        work_dir / "system" / "system" / "etc" / "selinux" / "mapping" / "31.0.compat.cil",
        work_dir / "system_ext" / "etc" / "selinux" / "system_ext_sepolicy.cil",
        work_dir / "system_ext" / "etc" / "selinux" / "mapping" / "31.0.cil",
        work_dir / "system_ext" / "etc" / "selinux" / "mapping" / "31.0.compat.cil",
        work_dir / "product" / "etc" / "selinux" / "product_sepolicy.cil",
        work_dir / "product" / "etc" / "selinux" / "mapping" / "31.0.cil",
        work_dir / "product" / "etc" / "selinux" / "mapping" / "31.0.compat.cil",
    ]
    present_cils = [p for p in donor_cils if p.exists()]
    if not present_cils:
        return set()

    defined: set[str] = set()
    for cil in present_cils:
        txt = cil.read_text(encoding="utf-8", errors="replace")
        defined.update(_CIL_TYPE_RX.findall(txt))

    vendor_types_file = repo_dir / "config" / "x6833b_vendor_types.txt"
    if vendor_types_file.exists():
        for ln in load_lines(vendor_types_file):
            s = ln.strip()
            if s and not s.startswith("#"):
                defined.add(s)
    return defined


def sanitize_selinux_contexts_and_rc(work_dir: Path, repo_dir: Path, stats: dict) -> set[str]:
    """Remap orphan OPlus-vendor SELinux types in property/seapp/file contexts and init .rc files.

    When OxygenOS 15 runs on X6833B's stock Android 12 vendor, vendor-only OPlus SELinux types
    (e.g. vendor_oplus_prop, vendor_engineer_prop, opluscamera_app_data_file, nativedump,
    oplus_fulldump) are not declared in vendor_sepolicy.cil. Leaving undefined types in
    *_property_contexts causes second-stage init PropertyInit() to fail with avc: denied
    { mac_admin } -> "Failed to initialize property area" at 3.8s!
    """
    defined = collect_defined_selinux_types(work_dir, repo_dir)
    if not defined:
        log("INFO: No donor CIL files found; skipping SELinux context sanitization")
        return set()

    se_dirs = [
        work_dir / "system" / "system" / "etc" / "selinux",
        work_dir / "system_ext" / "etc" / "selinux",
        work_dir / "product" / "etc" / "selinux",
    ]

    prop_remapped: list[str] = []
    seapp_remapped: list[str] = []
    other_ctx_remapped: list[str] = []
    rc_seclabels_removed: list[str] = []

    for se_dir in se_dirs:
        if not se_dir.exists():
            continue

        # 1. *_property_contexts: undefined u:object_r:<type>:s0 -> u:object_r:exported_default_prop:s0
        for pc in sorted(se_dir.glob("*property_contexts*")):
            if not pc.is_file():
                continue
            lines = load_lines(pc)
            out: list[str] = []
            changed = 0
            for ln in lines:
                s = ln.strip()
                if not s or s.startswith("#"):
                    out.append(ln)
                    continue

                def _fix_prop(m: re.Match[str]) -> str:
                    nonlocal changed
                    t = m.group(1)
                    if t not in defined:
                        changed += 1
                        prop_remapped.append(f"{pc.relative_to(work_dir).as_posix()}:{t}")
                        return "u:object_r:exported_default_prop:s0"
                    return m.group(0)

                out.append(_OBJ_CTX_RX.sub(_fix_prop, ln))
            if changed:
                write_lines(pc, out)
                log(f"Remapped {changed} undefined property context(s) in {pc.relative_to(work_dir).as_posix()}")

        # 2. *_seapp_contexts: undefined type=<t> -> type=app_data_file; domain=<d> -> domain=untrusted_app
        for sc in sorted(se_dir.glob("*seapp_contexts*")):
            if not sc.is_file():
                continue
            lines = load_lines(sc)
            out = []
            changed = 0
            for ln in lines:
                s = ln.strip()
                if not s or s.startswith("#"):
                    out.append(ln)
                    continue

                def _fix_seapp_type(m: re.Match[str]) -> str:
                    nonlocal changed
                    key, val = m.group(1), m.group(2)
                    if val not in defined:
                        changed += 1
                        fallback = "app_data_file" if key == "type" else "untrusted_app"
                        seapp_remapped.append(f"{sc.relative_to(work_dir).as_posix()}:{key}={val}->{fallback}")
                        return f"{key}={fallback}"
                    return m.group(0)

                out.append(re.sub(r"\b(type|domain)=([^\s]+)", _fix_seapp_type, ln))
            if changed:
                write_lines(sc, out)
                log(f"Remapped {changed} undefined seapp context(s) in {sc.relative_to(work_dir).as_posix()}")

        # 3. *_file_contexts / *_service_contexts / *_hwservice_contexts defense-in-depth
        for glob_pat, fallback_type in (
            ("*file_contexts*", "system_file"),
            ("*_service_contexts*", "default_android_service"),
            ("*hwservice_contexts*", "default_android_hwservice"),
        ):
            for cf in sorted(se_dir.glob(glob_pat)):
                if not cf.is_file():
                    continue
                lines = load_lines(cf)
                out = []
                changed = 0
                for ln in lines:
                    s = ln.strip()
                    if not s or s.startswith("#"):
                        out.append(ln)
                        continue

                    def _fix_obj(m: re.Match[str]) -> str:
                        nonlocal changed
                        t = m.group(1)
                        if t not in defined:
                            changed += 1
                            other_ctx_remapped.append(f"{cf.relative_to(work_dir).as_posix()}:{t}->{fallback_type}")
                            return f"u:object_r:{fallback_type}:s0"
                        return m.group(0)

                    out.append(_OBJ_CTX_RX.sub(_fix_obj, ln))
                if changed:
                    write_lines(cf, out)
                    log(f"Remapped {changed} undefined context(s) in {cf.relative_to(work_dir).as_posix()}")

    # 4. Init .rc files: comment out undefined seclabel u:r:<domain>:s0
    for init_base in (
        work_dir / "system" / "system" / "etc" / "init",
        work_dir / "system_ext" / "etc" / "init",
        work_dir / "product" / "etc" / "init",
    ):
        if not init_base.exists():
            continue
        for rc in sorted(init_base.rglob("*.rc")):
            lines = load_lines(rc)
            out = []
            changed = 0
            for ln in lines:
                m = _SECLABEL_RX.match(ln)
                if m and m.group(2) not in defined:
                    changed += 1
                    rc_seclabels_removed.append(f"{rc.relative_to(work_dir).as_posix()}:{m.group(2)}")
                    out.append(f"{m.group(1)}# [X6833B-port] removed undefined seclabel u:r:{m.group(2)}:s0")
                    continue
                out.append(ln)
            if changed:
                write_lines(rc, out)
                log(f"Removed {changed} undefined seclabel(s) in {rc.relative_to(work_dir).as_posix()}")

    stats["selinux_property_contexts_remapped"] = prop_remapped
    stats["selinux_seapp_contexts_remapped"] = seapp_remapped
    stats["selinux_other_contexts_remapped"] = other_ctx_remapped
    stats["rc_undefined_seclabels_removed"] = rc_seclabels_removed
    return defined


def load_oplus_my_metadata(work_dir: Path, merged_parts: list[str]) -> tuple[dict[str, str], dict[str, str]]:
    """Load UID/GID/mode/caps & SELinux contexts from all merged my_* configs keyed by <my_name>/<rel>."""
    cfg_dir = work_dir / "config"
    extra_fs: dict[str, str] = {}
    extra_fc: dict[str, str] = {}
    for my_name in merged_parts:
        for ln in load_lines(cfg_dir / f"{my_name}_fs_config"):
            parts = ln.strip().split(None, 1)
            if len(parts) != 2:
                continue
            norm = parts[0].lstrip("/")
            if norm == my_name or norm == "":
                extra_fs[my_name] = parts[1]
            elif norm.startswith(f"{my_name}/"):
                extra_fs[norm] = parts[1]
            else:
                extra_fs[f"{my_name}/{norm}"] = parts[1]

        for ln in load_lines(cfg_dir / f"{my_name}_file_contexts"):
            parts = ln.strip().split()
            if len(parts) < 2 or ln.strip().startswith("#"):
                continue
            norm = unescape_fc_path(parts[0]).lstrip("/")
            if norm == my_name or norm == "":
                extra_fc[my_name] = parts[-1]
            elif norm.startswith(f"{my_name}/"):
                extra_fc[norm] = parts[-1]
            else:
                extra_fc[f"{my_name}/{norm}"] = parts[-1]
    return extra_fs, extra_fc


def sync_erofs_configs(
    work_dir: Path,
    part: str,
    extra_fs: dict[str, str],
    extra_fc: dict[str, str],
    defined_types: set[str] | None = None,
) -> tuple[Path, Path]:
    cfg_dir = work_dir / "config"
    fs_cfg = cfg_dir / f"{part}_fs_config"
    fc_cfg = cfg_dir / f"{part}_file_contexts"
    part_dir = work_dir / part

    existing_fs: dict[str, str] = {}
    for ln in load_lines(fs_cfg):
        s = ln.strip()
        if s:
            existing_fs[s.split()[0]] = s

    existing_fc = load_lines(fc_cfg)
    fc_exact: set[str] = set()
    fc_unescaped: set[str] = set()
    for ln in existing_fc:
        s = ln.strip()
        if not s or s.startswith("#"):
            continue
        pat = s.split()[0]
        fc_exact.add(pat)
        fc_unescaped.add(unescape_fc_path(pat))

    walk_entries: list[tuple[str, Path]] = []
    for root, dirs, files in os.walk(part_dir, followlinks=False):
        dirs.sort()
        files.sort()
        rel_root = Path(root).relative_to(part_dir)
        for name in dirs + files:
            rel = (rel_root / name).as_posix()
            walk_entries.append((rel, Path(root) / name))

    sample_rels = [rel for rel, _ in walk_entries[:200]]
    fs_templates = [
        ("slash_rel", lambda r: f"/{r}"),
        ("slash_part_rel", lambda r: f"/{part}/{r}"),
        ("bare_rel", lambda r: r),
        ("bare_part_rel", lambda r: f"{part}/{r}"),
    ]
    fs_scores = {name: sum(1 for r in sample_rels if fn(r) in existing_fs) for name, fn in fs_templates}
    best_fs_name, best_fs_fn = max(fs_templates, key=lambda kv: fs_scores[kv[0]])

    fc_templates = [
        ("slash_rel", lambda r: f"/{r}"),
        ("slash_part_rel", lambda r: f"/{part}/{r}"),
    ]
    fc_scores = {name: sum(1 for r in sample_rels if fn(r) in fc_unescaped) for name, fn in fc_templates}
    best_fc_name, best_fc_fn = max(fc_templates, key=lambda kv: fc_scores[kv[0]])

    mount_point = f"/{part}" if "part_rel" in best_fs_name else "/"
    mkfs_opts_file = cfg_dir / f"{part}_mkfs_options"
    if mkfs_opts_file.exists():
        m = re.search(r"--mount-point[=\s]+(\S+)", mkfs_opts_file.read_text(encoding="utf-8", errors="replace"))
        if m:
            mount_point = m.group(1).strip('"\'')
    elif (cfg_dir / f"{part}_mount_point").exists():
        mp_txt = (cfg_dir / f"{part}_mount_point").read_text(encoding="utf-8").strip()
        if mp_txt:
            mount_point = mp_txt
    (cfg_dir / f"{part}_mount_point").write_text(mount_point + "\n", encoding="utf-8")

    new_fs_lines: list[str] = []
    seen_keys: set[str] = set()
    for hk in ("/", "/lost+found", part, f"/{part}", f"{part}/lost+found", f"/{part}/lost+found"):
        if hk in existing_fs and hk not in seen_keys:
            new_fs_lines.append(existing_fs[hk])
            seen_keys.add(hk)
    if not new_fs_lines:
        new_fs_lines.append(f"{mount_point} 0 0 0755")

    matched_fs = 0
    fallback_fs = 0
    added_fc = 0
    for rel, full in walk_entries:
        fs_key = best_fs_fn(rel)
        if fs_key in existing_fs:
            new_fs_lines.append(existing_fs[fs_key])
            matched_fs += 1
        elif part == "system" and rel in extra_fs:
            new_fs_lines.append(f"{fs_key} {extra_fs[rel]}")
            matched_fs += 1
        else:
            if full.is_symlink():
                uid_gid_mode = "0 0 0644"
            elif full.is_dir():
                uid_gid_mode = "0 2000 0755" if rel.endswith("/bin") or rel == "bin" else "0 0 0755"
            elif "/bin/" in f"/{rel}" or rel.endswith(".sh"):
                uid_gid_mode = "0 2000 0755"
            else:
                uid_gid_mode = "0 0 0644"
            new_fs_lines.append(f"{fs_key} {uid_gid_mode}")
            fallback_fs += 1

        fc_raw = best_fc_fn(rel)
        if fc_raw not in fc_unescaped:
            fc_pat = "/" + escape_fc_path(fc_raw.lstrip("/"))
            if fc_pat not in fc_exact:
                cand_ctx = extra_fc.get(rel, "") if part == "system" else ""
                cand_valid = is_valid_selinux_ctx(cand_ctx)
                if cand_valid and defined_types:
                    m_ctx = _OBJ_CTX_RX.search(cand_ctx)
                    cand_valid = bool(m_ctx and m_ctx.group(1) in defined_types)
                if cand_valid:
                    ctx = cand_ctx
                elif part == "system" and "/" not in rel:
                    ctx = "u:object_r:rootfs:s0"
                elif "/lib/" in f"/{rel}" or "/lib64/" in f"/{rel}" or rel.endswith(".so"):
                    ctx = "u:object_r:system_lib_file:s0"
                else:
                    ctx = "u:object_r:system_file:s0"
                existing_fc.append(f"{fc_pat} {ctx}")
                fc_exact.add(fc_pat)
                fc_unescaped.add(fc_raw)
                added_fc += 1

    total_entries = len(walk_entries)
    hit_pct = (100.0 * matched_fs / total_entries) if total_entries else 100.0
    log(
        f"Synced {part} EROFS configs: preserved {matched_fs}/{total_entries} ({hit_pct:.1f}%), "
        f"+{fallback_fs} fallback fs_config, +{added_fc} file_contexts, mp={mount_point}"
    )
    if existing_fs and total_entries >= 50 and hit_pct < 80.0:
        raise RuntimeError(f"fs_config match rate for {part} is only {hit_pct:.1f}%! Refusing to pack.")

    write_lines(fs_cfg, new_fs_lines)
    write_lines(fc_cfg, existing_fc)
    return fs_cfg, fc_cfg


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work-dir", required=True, type=Path)
    ap.add_argument("--repo-dir", required=True, type=Path)
    ap.add_argument("--build-tools-dir", type=Path, default=None)
    ap.add_argument("--apktool-jar", type=Path, default=None)
    ap.add_argument("--vndk31-apex", type=Path, default=None)
    ap.add_argument("--skip-debloat", action="store_true")
    ap.add_argument("--performance-build", action="store_true")
    args = ap.parse_args()

    stats: dict = {"target": "Infinix-X6833B", "donor": "CPH2605_15.0.0.2000(EX01)"}
    if not args.skip_debloat:
        apply_debloat(args.work_dir, args.repo_dir / "config" / "debloat.txt", stats)
    merged_my = merge_oplus_my_partitions(args.work_dir, stats)
    merge_my_product_overlay(args.work_dir, stats)
    patch_props(args.work_dir, stats, performance_build=args.performance_build)
    patch_kernel510_init_shims(args.work_dir, args.repo_dir, stats)
    patch_selinux_genfscon_conflicts(args.work_dir, args.repo_dir, stats)
    defined_types = sanitize_selinux_contexts_and_rc(args.work_dir, args.repo_dir, stats)
    patch_vintf_vndk31(args.work_dir, args.vndk31_apex, stats, args.build_tools_dir)
    patch_libutils_for_kernel510(args.work_dir, stats)
    patch_surfaceflinger_for_hwc23(args.work_dir, stats)
    patch_inputflinger_for_power_button(args.work_dir, stats)
    patch_services_for_backlight(
        args.work_dir,
        stats,
        apktool_jar=args.apktool_jar,
        build_tools_dir=args.build_tools_dir,
    )
    install_x6833b_overlays(args.work_dir, args.repo_dir, args.build_tools_dir, stats)

    extra_fs, extra_fc = load_oplus_my_metadata(args.work_dir, merged_my)
    for part in ("system", "product", "system_ext"):
        if (args.work_dir / part).exists():
            sync_erofs_configs(args.work_dir, part, extra_fs, extra_fc, defined_types=defined_types)

    report_path = args.work_dir / "port_report.json"
    report_path.write_text(json.dumps(stats, indent=2) + "\n", encoding="utf-8")
    log(f"Porting step completed cleanly -> {report_path}")


if __name__ == "__main__":
    main()
