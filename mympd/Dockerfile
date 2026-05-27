# syntax=docker/dockerfile:1.7
#
# myMPD web UI built from source. The upstream project does not publish
# pull-able public Docker images, so we compile the released tag ourselves
# from a slim Debian base, the same pattern the airplay container next door
# uses for shairport-sync.

ARG MYMPD_REF=v25.0.2
ARG DEBIAN_VERSION=bookworm-slim

# ---------------------------------------------------------------------------
# Build stage
# ---------------------------------------------------------------------------
FROM debian:${DEBIAN_VERSION} AS builder

ARG MYMPD_REF

ENV DEBIAN_FRONTEND=noninteractive

RUN apt-get update && apt-get install -y --no-install-recommends \
        build-essential \
        ca-certificates \
        cmake \
        git \
        jq \
        libflac-dev \
        libid3tag0-dev \
        liblua5.4-dev \
        libpcre2-dev \
        libssl-dev \
        lua5.4 \
        perl \
        pkg-config \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /src

RUN git clone --depth 1 --branch ${MYMPD_REF} \
        https://github.com/jcorporation/myMPD.git mympd \
 && cd mympd \
 && cmake -B build \
        -DCMAKE_BUILD_TYPE=Release \
        -DCMAKE_INSTALL_PREFIX=/usr \
        -DMYMPD_DOC=OFF \
        -DMYMPD_MANPAGES=OFF \
 && cmake --build build -j"$(nproc)" \
 && DESTDIR=/staging cmake --install build

# ---------------------------------------------------------------------------
# Runtime stage
# ---------------------------------------------------------------------------
FROM debian:${DEBIAN_VERSION}

ENV DEBIAN_FRONTEND=noninteractive

RUN apt-get update && apt-get install -y --no-install-recommends \
        ca-certificates \
        libflac12 \
        libid3tag0 \
        liblua5.4-0 \
        libpcre2-8-0 \
        libssl3 \
        tini \
    && rm -rf /var/lib/apt/lists/* \
    && mkdir -p /var/lib/mympd /var/cache/mympd \
    && chmod 0777 /var/lib/mympd /var/cache/mympd

COPY --from=builder /staging/ /
RUN ldconfig

EXPOSE 8080 8443

ENTRYPOINT ["tini", "--"]
CMD ["mympd"]
