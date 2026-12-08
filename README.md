# OxygenOS 15 Global (Android 15) for Infinix Note 30 (`X6833B`)

[![Download Single ZIP](https://img.shields.io/badge/Download-Single%20ZIP%20(4.18%20GiB)-FF6600?style=for-the-badge&logo=sourceforge&logoColor=white)](https://sourceforge.net/projects/infinix-x6833b-roms/files/OxygenOS-15/OxygenOS15-CPH2605_15.0.0.2000_EX01-X6833B-Port-r10.zip/download)
[![Latest Release](https://img.shields.io/github/v/release/Rimsovannara/oxygenos15_port_infinix_X6833B?style=for-the-badge&label=Latest&color=2ea44f)](https://github.com/Rimsovannara/oxygenos15_port_infinix_X6833B/releases/latest)
[![Android 15](https://img.shields.io/badge/Android-15-3DDC84?style=for-the-badge&logo=android&logoColor=white)](#what-works-live-verified-on-x6833b)
[![No Root](https://img.shields.io/badge/Root-Not%20Included-blue?style=for-the-badge)](#safety-guarantees)

Clean, **live-verified OxygenOS 15 Global (`CPH2605_15.0.0.2000(EX01)` / Android 15)** recovery-flashable ROM for the **Infinix Note 30 (`X6833B`, MediaTek Helio G99 `MT6789`)**, ported from **OnePlus Nord N30 SE (`CPH2605`)** — a hardware twin (`2×A76 + 6×A55 + Mali-G57 MC2 + 1080p IPS LCD + Side Fingerprint`).

---

## Easy 1-Click Download (`r10` — Latest)

> **New to flashing?** Click the single-file SourceForge link below — **you do NOT need to download or merge `.zip.000 / .001 / .002` files!**

- **Direct Single Flashable ZIP (Recommended):**
  [**OxygenOS15-CPH2605_15.0.0.2000_EX01-X6833B-Port-r10.zip** (`4.18 GiB`)](https://sourceforge.net/projects/infinix-x6833b-roms/files/OxygenOS-15/OxygenOS15-CPH2605_15.0.0.2000_EX01-X6833B-Port-r10.zip/download)
- **GitHub Release & SHA-256:** [`experimental-r10`](https://github.com/Rimsovannara/oxygenos15_port_infinix_X6833B/releases/latest)
- **SHA-256:** `231fbfd365a64695ca94eba3adc707b74d5c24fc7b2af2988b7812264733570d`

---

## Beginner Step-by-Step Install Guide

### What You Need First
- **Infinix Note 30 (`X6833B`)** with an unlocked bootloader and stock **Android 14 (`240703V808`)** base.
- A custom recovery installed: [OrangeFox R12.0 A14](https://github.com/Rimsovannara/ofox_device_infinix_X6833B/releases/tag/v2.0-A14-240703V808) · [TWRP A14](https://github.com/Rimsovannara/recovery_device_infinix_X6833B/releases/tag/v2.0-A14-240703V808) · [PBRP A14](https://github.com/Rimsovannara/pbrp_device_infinix_X6833B/releases/tag/v2.0-A14-240703V808) · [SHRP A14](https://github.com/Rimsovannara/shrp_device_infinix_X6833B/releases/tag/v2.0-A14-240703V808) · [Lineage Recovery A14](https://github.com/Rimsovannara/lineage_recovery_infinix_X6833B/releases/tag/v2.0-A14-240703V808)
- Back up your photos/files before starting (first install wipes internal storage).

### 4 Simple Steps
1. **Download** [`OxygenOS15-CPH2605_15.0.0.2000_EX01-X6833B-Port-r10.zip`](https://sourceforge.net/projects/infinix-x6833b-roms/files/OxygenOS-15/OxygenOS15-CPH2605_15.0.0.2000_EX01-X6833B-Port-r10.zip/download) to your phone or SD card.
2. **Boot into Recovery** (OrangeFox / TWRP / PBRP / SHRP) and **Install / Flash** the ZIP directly.
3. **First Install / Coming from another ROM:** Tap **Wipe → Format Data** → type `yes` and confirm. *(Updating from `r8/r9`? You can skip Format Data.)*
4. Tap **Reboot → System** and wait ~2 minutes for first boot (`124 s` measured on `X6833B`).

---

## What Works (Live-Verified on `X6833B`)

- **Boot & Stability:** `124.0 s` clean first boot after standard OrangeFox Format Data, **`0` crashes / `0` ANRs**.
- **Display & Backlight (`r8/r9` fixed):** `1080×2460 @ 120 / 90 / 60 Hz`, `460 DPI`, **true pitch-black screen off (`hw_bl=0`)** and full `0–4095` 12-bit IPS LCD brightness slider via patched `services.jar` + `LightsService`.
- **Power Button (`r10` fixed):** Instant physical Power on/off with **zero `InputReader` freeze** — patched `lib_inputflingerEx.so` (`saupwkProcessKey` + `saupwkIMInit`) so physical Power presses never block waiting for OPlus's missing `IOplusProject` HAL, plus instant Power Menu (`LONG_PRESS_POWER_GLOBAL_ACTIONS`) and no OLED fade/doze lag.
- **OPlus Camera (`r10` fixed):** Merged `/my_product/product_overlay/*` into `/product` (`com.oplus.camera.unit.sdk.jar` + fixed XML header in `com.oplus.camera.unit.sdk_product.xml`) so `com.oplus.camera` launches without `NoClassDefFoundError`.
- **Connectivity & Hardware:** Dual-SIM 4G LTE (`M_V3_P10`), Wi-Fi, Bluetooth, 2 Cameras, Side Fingerprint (`0` HAL deaths), 32+64-bit hardware video codecs, Google Play Services & all global languages built in.
- **Performance:** Native Skia Vulkan HWUI (`skiavk`), single-pass Kawase blur, Helio G99 Champion 120 Hz SurfaceFlinger / GED / FPSGO / EAS `uclamp` / lockless UFS tuning.

---

## Technical Architecture & Safety Guarantees

- **Real Root `/my_*` Merging:** Merges OPlus `my_product`, `my_stock`, `my_heytap`, `my_region`, `my_carrier`, `my_bigball`, `my_manifest`, and `my_engineering` as real `/my_*` directories with preserved UID/GID/SELinux metadata and `87` conflicting CPH2605/MT6833 props neutralized.
- **Android 15 `VNDK 31` + OrangeFox Fix:** Bundles official SDK-35 `com.android.vndk.v31.apex` (32+64-bit) and fixes OrangeFox's unlabeled `/data/media/0` FBE issue in `init.x6833b_oxygenos15.rc`.
- **Zero Root & Safe Partitioning:** Never includes root. Only modifies `system`, `product`, and `system_ext` on the active slot — **never touches** `vendor`, `vendor_dlkm`, `odm_dlkm`, `boot`, `vendor_boot`, `proinfo`, or `nvram`. Automatically backs up `vbmeta` to `/sdcard/Download/` before patching AVB flags.
---

## All Infinix Note 30 (`X6833B`) ROMs & Recoveries Hub

Looking for another ROM for **Infinix Note 30 (`X6833B`)**? All single flashable ZIPs are hosted on [SourceForge (`infinix-x6833b-roms`)](https://sourceforge.net/projects/infinix-x6833b-roms/files/):

| ROM | Android | Latest | Status on `X6833B` | Direct Download |
| :--- | :---: | :---: | :--- | :--- |
| [**OxygenOS 15 Global**](https://github.com/Rimsovannara/oxygenos15_port_infinix_X6833B) | 15 | `r10` | Live-verified base (`r10`: fixed physical Power key freeze + OPlus Camera crash) | [SourceForge Single ZIP](https://sourceforge.net/projects/infinix-x6833b-roms/files/OxygenOS-15/OxygenOS15-CPH2605_15.0.0.2000_EX01-X6833B-Port-r10.zip/download) |
| [**HyperOS 4 China**](https://github.com/Rimsovannara/hyperos4_port_infinix_X6833B) | 17 | `r8` | Live-verified (locked `120 Hz`, Liquid Glass, full HW) | [SourceForge Single ZIP](https://sourceforge.net/projects/infinix-x6833b-roms/files/HyperOS4-China/HyperOS4-OS4.0.4.0.XOJCNXM-X6833B-Experimental-Port-r8.zip/download) |
| [**HyperOS 3 Global**](https://github.com/Rimsovannara/hyperos3_global_port_infinix_X6833B) | 16 | `r3` | Live-verified (`141s` boot, Global GMS, full HW) | [SourceForge Single ZIP](https://sourceforge.net/projects/infinix-x6833b-roms/files/HyperOS3-Global/HyperOS3-Global-OS3.0.308.0.WNFMIXM-X6833B-Port-r3.zip/download) |
| [**Evolution X 12.4 GAPPS**](https://github.com/Rimsovannara/aosp17_roms_infinix_X6833B) | 17 | `r3` | Live-verified (`77s` boot, full HW, `0` crashes) | [SourceForge Single ZIP](https://sourceforge.net/projects/infinix-x6833b-roms/files/AOSP-Android17/EvolutionX-12.4-GAPPS-A17-12.4-20261201-X6833B-r3.zip/download) |
| [**crDroid 13.1 GAPPS**](https://github.com/Rimsovannara/aosp17_roms_infinix_X6833B) | 17 | `r3` | Live-verified (`56s` boot, full HW, `0` crashes) | [SourceForge Single ZIP](https://sourceforge.net/projects/infinix-x6833b-roms/files/AOSP-Android17/crDroid-13.1-GAPPS-A17-13.1-20261202-X6833B-r3.zip/download) |
| [**Nothing OS 5.0 Global**](https://github.com/Rimsovannara/nothingos5_port_infinix_X6833B) | 17 | `r6` | Beta (`153s` boot, Wi-Fi/BT/Cam/FP OK; **no SIM RIL**) | [SourceForge Single ZIP](https://sourceforge.net/projects/infinix-x6833b-roms/files/NothingOS-5.0/NothingOS5-C5.0-261112-1938-X6833B-Port-r6.zip/download) |
| [**Pyongyang 2407 Modernized**](https://github.com/Rimsovannara/pyongyang2407_port_infinix_X6833B) | 17 | `r2` | Live-verified (`51s` boot, crDroid 13.1 + 2407 media pack) | [SourceForge Single ZIP](https://sourceforge.net/projects/infinix-x6833b-roms/files/Pyongyang-2407/Pyongyang2407-Modernized-A17-X6833B-r2.zip/download) |

**Compatible Android 14 Recoveries:** [OrangeFox R12.0 A14](https://github.com/Rimsovannara/ofox_device_infinix_X6833B/releases/tag/v2.0-A14-240703V808) · [TWRP A14](https://github.com/Rimsovannara/recovery_device_infinix_X6833B/releases/tag/v2.0-A14-240703V808) · [PBRP A14](https://github.com/Rimsovannara/pbrp_device_infinix_X6833B/releases/tag/v2.0-A14-240703V808) · [SHRP A14](https://github.com/Rimsovannara/shrp_device_infinix_X6833B/releases/tag/v2.0-A14-240703V808) · [Lineage Recovery A14](https://github.com/Rimsovannara/lineage_recovery_infinix_X6833B/releases/tag/v2.0-A14-240703V808)
