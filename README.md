# OxygenOS 15 Global (Android 15) Port for Infinix Note 30 (`X6833B`)

Automated GitHub Actions porting pipeline that builds a clean **OxygenOS 15 Global (`CPH2605_15.0.0.2000(EX01)` / Android 15)** recovery-flashable dynamic-partition ROM for the **Infinix Note 30 (`X6833B`, MediaTek Helio G99 `MT6789`)**, ported from **OnePlus Nord N30 SE (`CPH2605`)** — a hardware-twin MediaTek device (`2×A76 @ 2.2 GHz + 6×A55 @ 2.0 GHz + Mali-G57 MC2 + 1080p IPS LCD + Side-mounted FP`).

> **1-Click Single Flashable ZIP (SourceForge Global Mirrors):**
> [Download from SourceForge (`OxygenOS-15/`)](https://sourceforge.net/projects/hyperos4-infinix-x6833b/files/OxygenOS-15/)

> **Status:** Automated CI build with full EROFS permission, SELinux context, OPlus `my_*` symlink, SHA-256, and super partition budget verification. Hardware testing on `X6833B` is recommended after backing up your data. Does **not** include root (preserves any existing KernelSU-Next / Magisk on `boot`).

---

## Hardware-Twin Match

| Property | Target (`Infinix-X6833B`) | Donor (`OnePlus Nord N30 SE / CPH2605`) |
| --- | --- | --- |
| **OS / Android** | Stock Android 14 / Android 12 Vendor (`VNDK 31`) | **OxygenOS 15 Global (`15.0.0.2000`, Android 15)** |
| **CPU** | `2× Cortex-A76 @ 2.2 GHz + 6× Cortex-A55 @ 2.0 GHz` | `2× Cortex-A76 @ 2.2 GHz + 6× Cortex-A55 @ 2.0 GHz` |
| **GPU** | **Mali-G57 MC2** (Vulkan 1.1) | **Mali-G57 MC2** |
| **Display & Biometrics** | `1080p` IPS LCD + Side-mounted FP | `1080p` IPS LCD + Side-mounted FP |
| **Google Services** | Full Global GMS / Play Store / All Languages | Native Global OTA |

---

## Key Features & Helio G99 Optimizations

- **Automatic OPlus `my_*` Partition Merging**: Extracts and merges `my_product`, `my_stock`, `my_heytap`, `my_region`, `my_carrier`, `my_bigball`, `my_manifest`, `my_engineering`, and `my_preload` into `system/system/my_*` with `/my_* → /system/my_*` root symlinks and preserved UID/GID/mode/capabilities/SELinux contexts.
- **Champion 120 Hz Helio G99 Smoothness Stack**:
  - Native **Skia Vulkan HWUI** (`ro.hwui.use_vulkan=true`, `debug.hwui.renderer=skiavk`) + `SkiaGL` RenderEngine with single-pass **`Kawase` blur**.
  - Tuned 120 Hz SurfaceFlinger (`2 ms` HWC min, `11.1 / 13.8–16.6 ms` durations, `acquired_buffers=4`, `has_wide_color_display=false`, `vendor.debug.sf.cpupolicy=0`).
  - Mali-G57 MC2 GED fast GPU DVFS, MediaTek FPSGO 120 Hz rescue (`thrm_temp_th=75°C`), `6 ms` CFS preemption, EAS `uclamp` (`display=35%`, `foreground=15%`, `rt=360`), lockless UFS `none`, USAP Zygote pool, and LITTLE-core `dex2oat` isolation.
- **X6833B Hardware Fixes**: Signed `X6833BFrameworkResOverlay.apk` (12-bit IPS LCD backlight + exact auto-brightness curve), `VNDK 31` VINTF registration, Linux `5.10` BPF init shims, and HWC 2.3 `libsurfaceflinger.so` binary patch.

---

## Flashing Instructions

1. Download the single `.zip` from [SourceForge (`OxygenOS-15/`)](https://sourceforge.net/projects/hyperos4-infinix-x6833b/files/OxygenOS-15/) (or GitHub Releases).
2. Boot into **OrangeFox, TWRP, PBRP, or SHRP** recovery.
3. Flash the ZIP directly.
4. **First install / coming from another ROM:** go to **Wipe → Format Data** → type `yes`.
5. Tap **Reboot → System**.

### Safety Guarantees

- **ONLY** resizes and flashes `system`, `product`, and `system_ext` on the active slot.
- **NEVER** modifies `vendor`, `vendor_dlkm`, `odm_dlkm`, `boot` (root preserved), `vendor_boot` (recovery preserved), `proinfo`, or `nvram`.
- Automatically backs up `vbmeta` to `/sdcard/Download/vbmeta<slot>_backup_before_oxygenos15.img` before disabling AVB flags.
