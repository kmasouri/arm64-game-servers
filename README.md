# misty-river-286

Run Windows-only Steam game servers on ARM64 boards (tested target: Turing Pi 2 + RK1) using Docker.

> **Status:** Enshrouded runs with no slow server ticks (idle, kernel 6.18, `fex` runtime). Not yet measured with players connected: see [docs/findings.md](docs/findings.md).

## Quick start

```sh
cd games/enshrouded
docker compose up -d        # first run builds the base image and downloads the server (~10 GB)
docker compose logs -f      # wait for "HostOnline"
```

Then join from Enshrouded at `<board-ip>:15637`. For players outside your network, forward **UDP 15637–15638** on the router to the board. Server name, passwords and slots are in `games/enshrouded/data/server/enshrouded_server.json`, which is created on first start. Restart after editing it.

## How it works

**The board:** a small computer with a phone-style chip (ARM). Normal gaming PCs use Intel/AMD chips (x86). The two speak different machine languages.

**The game server:** a program that players' games connect to and that runs the shared world. Many servers (like Enshrouded) only exist as Windows programs for Intel/AMD chips.

**So the server has two problems on an ARM board:**

| Problem | Fix |
|---|---|
| It's a Windows program, and the board runs Linux | **Wine**: pretends to be Windows |
| It's written for Intel/AMD chips, and the board is ARM | **Translator** (box64 or FEX): converts the instructions live |

**How it stacks up:**

```
Game server (Windows, Intel/AMD)
        ↓
Wine          ← fakes Windows
        ↓
box64 / FEX   ← translates Intel/AMD → ARM
        ↓
ARM board (Linux)
```

**The other pieces:**

- **SteamCMD:** Valve's downloader for server files. You don't need to own a game to download its server. It's a 32-bit Intel program, so it runs under **box86**, a 32-bit translator.
- **Docker:** wraps all of this in a sealed box. You run one command, the server starts, and nothing else on the system gets touched.
- **Base image** (`base/`): the box with Wine, the translators and SteamCMD already installed.
- **Game folder** (`games/<name>/`): a small compose file that says "download game X, run program Y."
- **Two runtimes**, chosen per game with `RUNTIME`:
  - `box64`: Intel/AMD Wine, fully translated by box64. Slower, more proven.
  - `fex`: ARM-native Wine (Hangover) where FEX translates only the game's own code. Less tested.

### fex vs box64: who translates what

Wine doesn't emulate anything: it is a set of fake Windows system libraries. Only **Intel instructions** need translating, and which code is Intel depends on how Wine was built.

```
fex (Hangover)                         box64
Game code (Intel)  → FEX translates    Game code (Intel)  → box64 translates
Wine (ARM)         → runs directly     Wine (Intel)       → box64 translates too
```

**Hangover** is Wine built for ARM with FEX plugged in, using the same trick Windows on ARM laptops use (ARM64EC): translated game code calls the native ARM Wine directly. Every Windows call (network, file, thread sync) skips translation, which is why `fex` uses about half the CPU of `box64`.

## Layout

```
base/
  Dockerfile           Wine (x86 + Hangover), box64, box86, SteamCMD, winetricks
  bin/entrypoint       install/update → Wine setup → launch → clean stop
  bin/steamcmd         SteamCMD wrapper (box86)
games/
  enshrouded/          compose.yml for Enshrouded
docs/
  findings.md          what broke, what fixed it, measurements
```

## Game settings (environment variables)

| Variable | Meaning | Default |
|---|---|---|
| `APP_ID` | Steam app ID of the dedicated server | required |
| `SERVER_EXE` | Server program, relative to the install folder | required |
| `SERVER_ARGS` | Launch arguments (quotes allowed) | empty |
| `RUNTIME` | `box64` or `fex` (Enshrouded uses `fex`) | `box64` |
| `PLATFORM` | `windows` (via Wine) or `linux` (x86-64 Linux server via box64) | `windows` |
| `UPDATE_ON_START` | Check for updates on every start | `true` |
| `WINETRICKS` | Extra Windows runtimes to install once, e.g. `vcrun2022` | empty |
| `STOP_TIMEOUT` | Seconds to wait for a clean save on stop | `60` |

Stopping the container sends the server Ctrl+C so it saves before it exits.

## Results

Kernel 6.18 (Armbian `current`), 2 minutes idle:

| Game | Runtime | Works | Slow-tick warnings | CPU | RAM |
|---|---|---|---|---|---|
| Enshrouded | **fex (Hangover 11.16)**, the default | ✅ | **0** | ~45% | ~1 GB |
| Enshrouded | box64 (Wine 10.20) + ntsync | ✅ | **0** | ~110% | ~1.5 GB |

On the older 5.10 kernel, both runtimes logged 22–23 slow ticks in the same test (~27 ms per tick against a <16 ms target). Details and reasons: [docs/findings.md](docs/findings.md).

## Versions

Pinned as `ARG`s at the top of `base/Dockerfile`, as of November 2026:

| Piece | Version | Used for | Latest? |
|---|---|---|---|
| [Hangover](https://github.com/AndreRH/hangover) (ARM Wine + FEX) | 11.16 | running the game (`fex`) | ✅ |
| [Kron4ek Wine](https://github.com/Kron4ek/Wine-Builds) staging-tkg | 10.20 | running the game (`box64`) | ⚠️ pinned: Wine 11 crashes under box64 |
| box64 | apt, built nightly | `box64` runtime | ✅ |
| box86 | apt, built nightly | SteamCMD | ✅ |
| Base image | Ubuntu 24.04 | container | Hangover also ships 26.04 builds; untested |

## Host requirements

- ARM64 Linux with a **4K memory page size**. Check with `getconf PAGESIZE`; it should print `4096`.
- 32-bit ARM support in the kernel (`CONFIG_COMPAT=y`), needed for box86 and SteamCMD
- For `box64`: kernel 6.14+ with ntsync (`sudo modprobe ntsync`; `ls /dev/ntsync`). Enshrouded's compose file passes `/dev/ntsync` into the container. Without it, `box64` lags. `fex` doesn't use it.
- Docker with Compose
- 16 GB+ RAM recommended, and 10–30 GB of disk per game

## Credits / references

- [tsx-cloud/enshrouded-arm](https://github.com/tsx-cloud/enshrouded-arm) and [tsx-cloud/steamcmd-wine-ntsync](https://github.com/tsx-cloud/steamcmd-wine-ntsync)
- [AndreRH/hangover](https://github.com/AndreRH/hangover)
- [FEX-Emu](https://github.com/FEX-Emu/FEX), [box64](https://github.com/ptitSeb/box64), [box86](https://github.com/ptitSeb/box86)
- [Kron4ek/Wine-Builds](https://github.com/Kron4ek/Wine-Builds)
- [Ryan Fortner's box64/box86 apt repos](https://github.com/ryanfortner)
