# syntax=docker/dockerfile:1.7
#
# Internet radio player: Music Player Daemon (MPD) built on a slim Debian base.
#
# The container runs MPD only -- the web UI (myMPD) lives in its own image
# and talks to this one over the docker network on TCP 6600. Audio leaves the
# container through the host's PipeWire-Pulse socket bind-mounted at
# /run/pulse, the same pattern used by the airplay receiver alongside this
# project.

ARG DEBIAN_VERSION=bookworm-slim

FROM debian:${DEBIAN_VERSION}

ENV DEBIAN_FRONTEND=noninteractive

RUN apt-get update && apt-get install -y --no-install-recommends \
        mpd \
        mpc \
        ca-certificates \
        tini \
    && rm -rf /var/lib/apt/lists/* \
    && mkdir -p /var/lib/mpd/music /var/lib/mpd/playlists

EXPOSE 6600

ENTRYPOINT ["tini", "--"]
CMD ["mpd", "--no-daemon", "/etc/mpd.conf"]
