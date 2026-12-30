# ARM64 Game Servers

Run dedicated game servers on ARM64 Linux with Docker.

## Supported games

| Game | Tested hardware | Server configuration |
|---|---|---|
| Enshrouded | Turing Pi 2 with RK1 | [Docker Compose](games/enshrouded/compose.yml) |
| Project Zomboid | Turing Pi 2 with RK1 | [Docker Compose](games/project-zomboid/compose.yml) |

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

Both games run without a tunnel by default. To share games without forwarding router ports, run one [Docker agent](https://playit.gg/account/setup/wizard/new-account/docker/docker-name) per host and create a tunnel for each game. Start the agent separately so restarting a game leaves the other tunnels up.

1. On the node running the games, run `hostname -s` and use that name for the agent in playit's Docker wizard. Each node needs its own agent key.
2. From the repository root, save **only the key value** from the wizard in `playit/secret.key` (no `SECRET_KEY=` prefix). Keep this file private and local to the node. Git ignores it.
3. Start the shared agent and look for `playit connected` in the logs.

```sh
chmod 600 playit/secret.key
docker compose -f playit/compose.yml up -d
docker compose -f playit/compose.yml logs -f
```

The agent uses the host network. It can reach any port on the host, so only configure tunnels for the game ports you intend to share. Set a game password before creating a tunnel. In [playit.gg](https://playit.gg/), select the agent for that node and use **127.0.0.1** as the local IP.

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

Disable an individual tunnel in the dashboard. To stop all tunnels on this node while keeping the games running, use `docker compose -f playit/compose.yml down`. After replacing a key, run `docker compose -f playit/compose.yml up -d --force-recreate`.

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

## Layout

```
base/
  Dockerfile           Wine (x86 + Hangover), box64, box86, SteamCMD, winetricks
  bin/entrypoint       install/update → Wine setup → launch → clean stop
  bin/steamcmd         SteamCMD wrapper (box86)
playit/                optional shared tunnel agent for this host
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

| Game | Runtime | Works | Notes |
|---|---|---|---|
| Enshrouded | box64 (Wine 10.20) | ✅ | Slight hit delay. Server ticks ~27 ms; target <16 ms |
| Enshrouded | fex (Hangover 11.16) | ✅ | ~24 ms ticks, less RAM |
| Enshrouded | box64 + esync (Wine 9.22) | ✅ test only | **0 slow ticks**, half the CPU. Not yet the default |

Details and reasons: [docs/findings.md](docs/findings.md).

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
