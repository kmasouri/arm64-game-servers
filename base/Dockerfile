# Base image for running x86 Steam dedicated servers on ARM64.
#
# Two Wine runtimes, picked per game with RUNTIME=box64|fex:
#   box64: x86-64 Wine (Kron4ek build) fully translated by box64
#   fex:   ARM64 Wine from Hangover; FEX translates only the game's x64 code
# SteamCMD (32-bit x86 Linux) runs under box86; box64's 32-bit mode (box32)
# corrupts SteamCMD's heap mid-download.
FROM ubuntu:24.04

ARG DEBIAN_FRONTEND=noninteractive
# Use board-tuned builds if they exist for your SoC, e.g. box64-rk3588 / box86-rk3588.
ARG BOX64_PKG=box64
ARG BOX86_PKG=box86-generic-arm
ARG WINE_X86_VERSION=10.20
ARG WINE_X86_FLAVOR=staging-tkg-amd64-wow64
ARG HANGOVER_VERSION=11.16
ARG HANGOVER_DISTRO=ubuntu2404_noble

# Base tools, armhf libs for 32-bit SteamCMD, and native ARM64 libs that box64
# hands Wine in place of x86 ones.
RUN dpkg --add-architecture armhf \
 && apt-get update \
 && apt-get install -y --no-install-recommends \
      ca-certificates curl gnupg xz-utils tar cabextract unzip procps jq tini \
      xvfb xauth \
      libc6:armhf libstdc++6:armhf libncurses6:armhf \
      libfreetype6 libfontconfig1 fonts-liberation \
      libx11-6 libxext6 libxrender1 libxcomposite1 libxcursor1 libxi6 \
      libxrandr2 libxinerama1 libxfixes3 libxkbcommon0 \
      libgnutls30t64 libglib2.0-0t64 libdbus-1-3 libunwind8 libusb-1.0-0 \
      libasound2t64 libpulse0 libsdl2-2.0-0 libgl1 libegl1 libvulkan1 \
      libkrb5-3 libgssapi-krb5-2 libpcap0.8t64 \
 && rm -rf /var/lib/apt/lists/*

# box64 (x86-64) and box86 (32-bit x86, armhf package)
RUN for box in box64 box86; do \
      curl -fsSL "https://ryanfortner.github.io/${box}-debs/KEY.gpg" \
        | gpg --dearmor -o "/usr/share/keyrings/${box}.gpg" \
   && echo "deb [signed-by=/usr/share/keyrings/${box}.gpg] https://ryanfortner.github.io/${box}-debs/debian ./" \
        > "/etc/apt/sources.list.d/${box}.list"; \
    done \
 && apt-get update \
 && apt-get install -y --no-install-recommends "${BOX64_PKG}" "${BOX86_PKG}:armhf" \
 && rm -rf /var/lib/apt/lists/*

# x86-64 Wine for the box64 runtime
RUN mkdir -p /opt/wine-x86 \
 && curl -fsSL "https://github.com/Kron4ek/Wine-Builds/releases/download/${WINE_X86_VERSION}/wine-${WINE_X86_VERSION}-${WINE_X86_FLAVOR}.tar.xz" \
      | tar -xJ -C /opt/wine-x86 --strip-components=1

# Hangover (ARM64 Wine + FEX) for the fex runtime
RUN mkdir -p /tmp/hangover \
 && curl -fsSL -o /tmp/hangover/hangover.tar \
      "https://github.com/AndreRH/hangover/releases/download/hangover-${HANGOVER_VERSION}/hangover_${HANGOVER_VERSION}_${HANGOVER_DISTRO}_arm64.tar" \
 && tar -xf /tmp/hangover/hangover.tar -C /tmp/hangover \
 && apt-get update \
 && apt-get install -y --no-install-recommends $(find /tmp/hangover -name '*.deb') \
 && rm -rf /tmp/hangover /var/lib/apt/lists/*

# winetricks, for games that need extra Windows runtimes (VC++ etc.)
RUN curl -fsSL -o /usr/local/bin/winetricks \
      https://raw.githubusercontent.com/Winetricks/winetricks/master/src/winetricks \
 && chmod +x /usr/local/bin/winetricks

# Non-root user that owns /data. Ubuntu images ship an "ubuntu" user at UID 1000.
RUN userdel -r ubuntu 2>/dev/null; \
    useradd -m -u 1000 -s /bin/bash steam \
 && mkdir -p /data /opt/steamcmd \
 && chown steam:steam /data /opt/steamcmd

COPY --chmod=755 bin/ /usr/local/bin/

# Warm up SteamCMD on ARM boards with 32-bit support. Hosted builders can defer it to first launch.
ARG STEAMCMD_WARMUP=true
USER steam
RUN curl -fsSL https://steamcdn-a.akamaihd.net/client/installer/steamcmd_linux.tar.gz \
      | tar -xz -C /opt/steamcmd \
 && test -x /opt/steamcmd/linux32/steamcmd \
 && if [ "$STEAMCMD_WARMUP" = true ]; then steamcmd +quit; fi
USER root

ENV DATA_DIR=/data \
    PLATFORM=windows \
    RUNTIME=box64 \
    UPDATE_ON_START=true \
    STOP_TIMEOUT=60 \
    WINEDEBUG=-all \
    BOX64_LOG=0

VOLUME /data
ENTRYPOINT ["tini", "--", "/usr/local/bin/entrypoint"]
