# Linux server with its own x86-64 JVM. No Wine or 32-bit ARM support needed.
FROM --platform=linux/amd64 ubuntu:26.04 AS guest

FROM ubuntu:26.04

ARG DEPOT_VERSION=3.4.0
ARG DEPOT_SHA256=d9fb612ccebc1db8eeea3b4045d2221ec70431381393ce908fb72f01d4f9c812
ARG FEX_VERSION=2612.1-1~r
ARG FEX_SHA256=a00e044fa064b0955c363941815f5a3485a6ff5e250ccdd65f0c88fdd29f9adc
COPY --from=guest / /opt/fex-rootfs/
# Use Docker's DNS and host mappings rather than the guest image's placeholders.
RUN apt-get update \
 && apt-get install -y --no-install-recommends ca-certificates curl unzip tini \
      libicu78 libssl3t64 libstdc++6 sqlite3 \
 && rm -rf /var/lib/apt/lists/* \
 && rm -f /opt/fex-rootfs/etc/resolv.conf /opt/fex-rootfs/etc/hosts /opt/fex-rootfs/etc/hostname

# Install the two headless binaries from FEX's ARMv8.2 package.
RUN curl -fsSL "https://ppa.launchpadcontent.net/fex-emu/fex/ubuntu/pool/main/f/fex-emu-armv8.2/fex-emu-armv8.2_${FEX_VERSION}_arm64.deb" -o /tmp/fex.deb \
 && echo "${FEX_SHA256}  /tmp/fex.deb" | sha256sum -c - \
 && dpkg-deb -x /tmp/fex.deb /tmp/fex \
 && install /tmp/fex/usr/bin/FEX /tmp/fex/usr/bin/FEXServer /usr/local/bin/ \
 && rm -rf /tmp/fex /tmp/fex.deb

ENV FEX_ROOTFS=/opt/fex-rootfs

# SteamCMD under box86 cannot load newer steamclient.so. Download natively instead.
RUN curl -fsSL "https://github.com/SteamRE/DepotDownloader/releases/download/DepotDownloader_${DEPOT_VERSION}/DepotDownloader-linux-arm64.zip" -o /tmp/depot.zip \
 && echo "${DEPOT_SHA256}  /tmp/depot.zip" | sha256sum -c - \
 && unzip -q /tmp/depot.zip -d /opt/depot && rm /tmp/depot.zip \
 && chmod +x /opt/depot/DepotDownloader \
 && usermod -l steam -d /home/steam -m ubuntu && groupmod -n steam ubuntu

COPY --chmod=755 entrypoint /usr/local/bin/
ENTRYPOINT ["tini", "--", "/usr/local/bin/entrypoint"]
