# ARM64 Game Servers

Run dedicated game servers on ARM64 Linux with Docker.

## Supported games

| Game | Tested hardware | Server configuration |
|---|---|---|
| Enshrouded | Turing Pi 2 with RK1 | [Docker Compose](games/enshrouded/compose.yml) |
| Project Zomboid | Turing Pi 2 with RK1 | [Docker Compose](games/project-zomboid/compose.yml) |

## Published Docker images

The [publish workflow](.github/workflows/publish.yaml) builds ARM64 images on pull requests and publishes them to GHCR when a GitHub release is published.

| Image | Used by |
|---|---|
| `ghcr.io/kmasouri/arm64-game-servers/project-zomboid` | Project Zomboid |
| `ghcr.io/kmasouri/arm64-game-servers/steam-base` | Enshrouded and compatible Steam dedicated servers |

Use a release tag to pin a version. Stable releases also update `latest`. Steam downloads the game files into the server's data directory at startup. The images contain the runtime and launch scripts. The published Steam base runs SteamCMD’s self-update on first launch, on an ARM64 host that supports 32-bit ARM programs. Swarm deployment files for the Turing Pi live in [turingpi-homelab](https://github.com/kmasouri/turingpi-homelab). New GHCR packages start private. Make them public for anonymous pulls or authenticate before deploying.

## Quick start

### Enshrouded

```sh
cd games/enshrouded
docker compose up -d        # first run builds the base image and downloads the server (~10 GB)
docker compose logs -f      # wait for "HostOnline"
```

Join at `<board-ip>:15637`. Server name, passwords and slots are in `data/server/enshrouded_server.json`, created on first start. Restart after editing it. For remote players, forward **UDP 15637–15638** to the board or use [playit.gg](#optional-playitgg-tunnel).

### Project Zomboid

```sh
cd games/project-zomboid
docker compose up -d --build
docker compose logs -f project-zomboid  # wait for "*** SERVER STARTED ****"
```

The first start installs about 7 GB of server files and creates a password-protected world. Allow several minutes for startup. Once the server is ready, run `python3 smoke-test.py` on the board to check the Steam and RakNet ports. In **Join → Favorites**, enter the board's LAN IP, port **16261**, and the server password. Use your own player username and password.

```sh
grep '^Password=' data/Zomboid/Server/servertest.ini  # join password
cat data/admin-password                              # initial admin password, keep private
```

Use `docker compose stop` to save and quit before editing `data/Zomboid/Server/servertest.ini`. Run `docker compose up -d` to start again. Back up `data/Zomboid/` for saves, settings and accounts. The server checks Steam's public branch on startup. You can set `UPDATE_ON_START=false` or change the Java heap limit (`MAX_HEAP=6g` by default) in `games/project-zomboid/.env`.

For remote players, forward **UDP 16261–16262** to the board or use the tunnel below. See the [Project Zomboid dedicated server guide](https://pzwiki.net/wiki/Dedicated_server) for game settings.

### Optional playit.gg tunnel

Run one shared playit.gg agent on the node hosting the games. The deployment lives under `services/playit/` in [turingpi-homelab](https://github.com/kmasouri/turingpi-homelab).

Set a game password before creating a tunnel. In the playit dashboard, select the agent for that node and use **127.0.0.1** as the local IP.

| Game | Tunnel | Local UDP ports |
|---|---|---|
| Enshrouded | Custom UDP, two consecutive ports | 15637–15638 |
| Project Zomboid | Project Zomboid preset | 16261–16262 initially, then match the assigned pair |

For **Project Zomboid**, [playit recommends matching the local and public ports](https://playit.gg/support/project-zomboid-linux/). For example, if assigned 10233 and 10234, set the tunnel's local starting port to 10233 and put these lines in `games/project-zomboid/.env`.

```dotenv
PZ_PORT=10233
PZ_UDP_PORT=10234
```

Run `docker compose -f games/project-zomboid/compose.yml up -d` from the repository root to apply the ports. This restarts Zomboid and changes its LAN ports too. Share the public IP and first port with players. In Zomboid, uncheck **Use Steam Relay** for this tunnel.

## How it works

**Project Zomboid** ships a Linux server. Its image uses ARM64 DepotDownloader to fetch Steam app 380870. FEX runs the bundled x86-64 Java runtime and game libraries using an Ubuntu x86-64 filesystem included in the image. The FEX package requires an ARMv8.2 or newer CPU. [DepotDownloader](https://github.com/SteamRE/DepotDownloader) · [FEX](https://github.com/FEX-Emu/FEX)

### Windows servers such as Enshrouded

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

### How the Enshrouded runtimes differ

Wine implements Windows APIs. The Wine build determines which code needs x86-64 translation.

```
fex (Hangover)                         box64
Game code (Intel)  → FEX translates    Game code (Intel)  → box64 translates
Wine (ARM)         → runs directly     Wine (Intel)       → box64 translates too
```

**Hangover** runs Wine natively on ARM and uses FEX for the game’s x86-64 code. The Enshrouded idle test below measured roughly half the CPU usage with Hangover FEX.

## Layout

```
base/
  Dockerfile           Wine (x86 + Hangover), box64, box86, SteamCMD, winetricks
  bin/entrypoint       install/update → Wine setup → launch → clean stop
  bin/steamcmd         SteamCMD wrapper (box86)
games/
  enshrouded/          compose.yml for Enshrouded
  project-zomboid/     Linux image, launcher and compose.yml for Project Zomboid
docs/
  findings.md          what broke, what fixed it, measurements
```

## Base image settings (environment variables)

| Variable | Meaning | Default |
|---|---|---|
| `APP_ID` | Steam app ID of the dedicated server | required |
| `SERVER_EXE` | Server program, relative to the install folder | required |
| `SERVER_ARGS` | Launch arguments (quotes allowed) | empty |
| `RUNTIME` | `box64` or `fex` | `box64` |
| `PLATFORM` | `windows` (via Wine) or `linux` (x86-64 Linux server via box64) | `windows` |
| `UPDATE_ON_START` | Check for updates on every start | `true` |
| `WINETRICKS` | Extra Windows runtimes to install once, e.g. `vcrun2022` | empty |
| `STOP_TIMEOUT` | Seconds to wait for a clean save on stop | `60` |

Stopping the container sends the server Ctrl+C so it saves before it exits.

## Results

Kernel 6.18 (Armbian `current`), two minutes idle. These measurements cover Enshrouded on the RK1.

| Game | Runtime | Works | Slow-tick warnings | CPU | RAM |
|---|---|---|---|---|---|
| Enshrouded | **fex (Hangover 11.16)**, the default | ✅ | **0** | ~45% | ~1 GB |
| Enshrouded | box64 (Wine 10.20) + ntsync | ✅ | **0** | ~110% | ~1.5 GB |

On the older 5.10 kernel, both runtimes logged 22–23 slow ticks in the same test (~27 ms per tick against a <16 ms target). Details and reasons: [docs/findings.md](docs/findings.md).

### Optional ntsync for Enshrouded

Enshrouded defaults to Hangover FEX. To run the box64 configuration tested above, use a Linux 6.14+ kernel with ntsync support and start with the override from `games/enshrouded/`.

```sh
sudo modprobe ntsync
test -c /dev/ntsync
docker compose -f compose.yml -f compose.box64-ntsync.yml up -d
```

Use the same two Compose files for subsequent updates or restarts. To return to Hangover FEX, run `docker compose up -d` with the base file alone.

## Host requirements

- ARM64 Linux with a **4K memory page size**. Check with `getconf PAGESIZE`; it should print `4096`.
- For Enshrouded, 32-bit ARM support in the kernel (`CONFIG_COMPAT=y`) for box86 and SteamCMD
- Docker with Compose
- 16 GB+ RAM recommended, and 10–30 GB of disk per game

## Credits / references

- [tsx-cloud/enshrouded-arm](https://github.com/tsx-cloud/enshrouded-arm) and [tsx-cloud/steamcmd-wine-ntsync](https://github.com/tsx-cloud/steamcmd-wine-ntsync)
- [AndreRH/hangover](https://github.com/AndreRH/hangover)
- [FEX-Emu](https://github.com/FEX-Emu/FEX), [box64](https://github.com/ptitSeb/box64), [box86](https://github.com/ptitSeb/box86)
- [Kron4ek/Wine-Builds](https://github.com/Kron4ek/Wine-Builds)
- [Ryan Fortner's box64/box86 apt repos](https://github.com/ryanfortner)
