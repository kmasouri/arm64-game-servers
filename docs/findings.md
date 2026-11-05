# Findings

Notes from getting Enshrouded running on a Turing Pi 2 RK1 (RK3588, 32 GB RAM, Ubuntu 22.04, kernel 5.10 Rockchip BSP), November 2026.

## What broke and what fixed it

| Problem | Why | Fix |
|---|---|---|
| SteamCMD failed with "Missing configuration" but exited 0 | Common first-run SteamCMD glitch, and SteamCMD's exit code can't be trusted | Entrypoint checks that the server exe exists and retries up to 3 times |
| SteamCMD crashed mid-download (`malloc(): invalid size`, `corrupted double-linked list`) | box64's 32-bit mode (**box32**) is experimental and corrupted SteamCMD's memory | Run SteamCMD under **box86** instead |
| After self-updating, SteamCMD looked for a `linuxarm64` build | Valve's new launcher script expects an ARM SteamCMD that doesn't ship yet | Wrapper sets `STEAM_PLATFORM=linux32` |
| Wine 11.21 crashed at setup (`virtual.c: set_mem_area_state: Assertion`) | Wine 11's memory handling doesn't get along with box64 | Pinned an older Wine |
| Server lag: slight delay on hits | See "The lag" below | **esync** (Wine 9.22), or **ntsync** with a newer kernel |
| Wine 9.22 + esync hung during first setup | Wine's background services never exit, so `wineserver -w` waits forever | Not fixed yet: setup needs a timeout then `wineserver -k` |

## The lag

**Symptom:** Enshrouded logs `Bad Performance ~27,000 us`. Each server update takes about 27 ms when it should take under about 16 ms. In game, hits register a frame or two late.

**It isn't CPU:** the busiest thread uses about 12% of one core, and total use is under one core out of 8. The threads spend their time **waiting**.

**What they wait on: wineserver.** On Windows, game threads coordinate ("I'm done, your turn") through the OS kernel, which is near-instant. Wine fakes this with a helper process called wineserver. Every handoff becomes a message and a reply, and wineserver is **single-threaded** (by design, for correctness), so every thread queues up at the same place.

Measured with nobody playing:

- About 15,000 waits per second across the game's threads
- About 2,700 handoffs per second through wineserver
- Game threads were blocked in `pipe_read` (waiting on wineserver) in about 95% of snapshots

**Things that didn't help:**

- Pinning the server to the fast A76 cores (`cpuset: "4-7"`). It's kept anyway, since it can't hurt.
- `WINEESYNC=1` on Wine 10.20. That Wine build doesn't contain esync at all, so the setting was silently ignored.
- Switching to the FEX runtime: about 24 ms instead of 27 ms. Slightly better, but the same bottleneck.

## How to fix the waiting

| Method | What it does | Needs | Status |
|---|---|---|---|
| **esync** | Handoffs go through Linux `eventfd`, skipping wineserver | Any kernel, and a Wine build that still includes esync (≤ 9.x) | ✅ Works on 5.10 |
| fsync | Same idea, faster | Kernel 5.16+ (`futex_waitv`) | ❌ Kernel too old |
| **ntsync** | Proper in-kernel Windows sync, the long-term answer | Kernel 6.14+ with `CONFIG_NTSYNC` | ❌ Kernel too old |

### Why esync is only in older Wine

esync was never in official Wine. It was an add-on patch carried by Wine-Staging, Proton and TKG builds. Once ntsync landed in Linux and Wine, those builds removed esync. So on kernel 5.10, the only choice is an older Wine:

- Kron4ek Wine **10.20** staging-tkg has ntsync and fsync, but no esync
- Kron4ek Wine **9.22** staging-tkg has esync ✅
- GE-Proton 11 (including its ARM64 build) has fsync and ntsync, but no esync

### esync test result (box64, Wine 9.22, `WINEESYNC=1`)

| | box64 / Wine 10.20 | fex / Hangover 11.16 | **box64 / Wine 9.22 + esync** |
|---|---|---|---|
| Slow-tick warnings in 2 min (idle) | 22 | 23 | **0** |
| Container CPU | ~75–90% | ~75% | **~45%** |
| wineserver handoffs/sec | ~2,700 | — | **~194** |
| RAM | 1.4 GB | 0.96 GB | 1.5 GB |

### After the kernel upgrade (Armbian, kernel 6.18 `current`)

Reinstalled with Armbian 26.11 (Ubuntu 26.04 base) and kernel 6.18.60 with `CONFIG_NTSYNC=m`. `/dev/ntsync` is passed into the container. Same test: 2 minutes idle, nobody playing.

| | fex / Hangover 11.16 | box64 / Wine 10.20 + ntsync |
|---|---|---|
| Uses ntsync | ❌ build has no ntsync support | ✅ ~100 ntsync handles in the game, ~1,000 in wineserver |
| Slow-tick warnings in 2 min (idle) | **0** | **0** |
| Container CPU | **~48%** | ~110% |
| RAM | **1.06 GB** | 1.46 GB |

- **The new kernel fixed fex on its own.** It went from 23 warnings to 0 without ntsync. The cause isn't proven; the likely candidates are the mainline scheduler and pipe/futex paths replacing the 5.10 BSP kernel.
- **ntsync works under box64:** box64 passes the ioctls straight through. It brings box64 to 0 warnings too, but box64 still costs about twice the CPU.
- **Decision:** keep `RUNTIME: fex`. The esync pin (Wine 9.22) is no longer needed.
- Not tested yet: with players connected.

## Why SteamCMD needs box86 (the 32-bit part)

- **SteamCMD is the only 32-bit program here.** Valve never made it 64-bit. It runs for a minute or two to download or update, then exits. Wine, box64 and the game server are all 64-bit.
- 32-bit programs run natively on 64-bit chips **of the same family**. SteamCMD is *Intel* 32-bit on an *ARM* chip, so it still needs translating.
- **box32** translates Intel 32-bit into ARM **64-bit**, changing the instruction set *and* the bit width at once. That's hard: pointer sizes and memory layout differ, and that's where it corrupted memory.
- **box86** translates Intel 32-bit into ARM **32-bit**, which the RK3588 runs natively (`CONFIG_COMPAT=y`). It only changes the instruction set, so it's simpler and well tested.
- If Valve ships an ARM SteamCMD (the launcher script already looks for one), box86 can go.

## Maintenance notes

- All versions are pinned as `ARG`s at the top of `base/Dockerfile`. When something breaks, bump or roll back one at a time.
- The entrypoint logs the Steam **build ID** on every start, so a breaking game update can be matched to a build.
- ~~Pinning to Wine 9.22 for esync~~: no longer needed on kernel 6.18. esync remains the fallback for old kernels only.
- **Done (November 2026):** moved to Armbian's `current` 6.18 kernel, which builds ntsync as a module (`CONFIG_NTSYNC=m`). Their `vendor` 6.1 kernel doesn't include it. Load it at boot with `echo ntsync | sudo tee /etc/modules-load.d/ntsync.conf`.
- The box64 Wine stays at 10.20 because Wine 11 crashes under box64. Hangover (11.16) builds don't include ntsync, so `fex` doesn't use it.
