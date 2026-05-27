# radio

Internet radio player that streams through the host's speakers. Two
containers: MPD (the audio engine) and myMPD (the web UI).

Real DAB reception needs a tuner dongle this machine does not have, so the
preloaded stations are the *internet streams* the same broadcasters publish
alongside their DAB+ feeds (BBC, RTV SLO, Deutschlandfunk, Radio France,
NPO, plus SomaFM and Radio Paradise for genre listening). Adding more is one
URL per line in `playlists/*.m3u`.

## Requirements

- Linux host (macOS and Windows aren't supported — audio is routed through
  the host's PipeWire-Pulse compatibility socket).
- `/run/user/$UID/pulse/native` must exist (any modern desktop Linux with
  PipeWire-Pulse or PulseAudio will have this).
- Docker + Docker Compose v2.

## Usage

```sh
cp .env.example .env       # tweak PUID/PGID/AUDIO_GID if not defaults
docker compose build
docker compose up -d
```

Sensible defaults work on Debian/Ubuntu single-user installs out of the box.
On other distros, set `AUDIO_GID` to the GID of the host `audio` group
(`getent group audio | cut -d: -f3`).

- **Focused UI**: <http://localhost:8501> — search, favorites, play/pause, volume, next/prev favorite. The one to use day-to-day.
- **Full myMPD**: <http://localhost:8500> — heavier UI with WebradioDB, partitions, lyrics, etc.
- MPD protocol: `localhost:6600` (for `mpc`, `ncmpcpp`, etc.)

The myMPD container's autoconfig already points at `mpd:6600` via env vars,
so the web UI talks to MPD on first boot with no manual setup. Open
*Browse → Playlists* to see the preloaded station lists.

Quick play from the CLI:

```sh
mpc -h localhost -p 6600 load somafm    # queues the playlist
mpc play
mpc volume 70
```

## Audio routing

MPD outputs to the host's PipeWire-Pulse compatibility socket bind-mounted
at `/run/pulse`. Whatever your host's default sink is at the time of
playback is what plays. Switch the sink with `pavucontrol` or
`wpctl set-default <id>` on the host -- the change takes effect on the
next stream.

## Adding stations

Drop a new `.m3u` file in `./playlists/`. The format is:

```
#EXTM3U
#EXTINF:-1,Station Name
https://stream.example.com/path
```

MPD picks them up automatically (`auto_update yes`). They appear in the web
UI under *Browse → Playlists* and can be loaded with `mpc load <name>`.

## Layout

```
.
├── Dockerfile              # mpd + mpc on debian:bookworm-slim
├── mympd/Dockerfile        # myMPD built from source (jcorporation v25.0.2)
├── ui/                     # focused radio UI (Flask + vanilla JS)
│   ├── Dockerfile
│   ├── app.py              # /api/{search,favorites,play,toggle,volume,next,prev,status}
│   ├── requirements.txt
│   └── static/             # index.html, style.css, app.js
├── docker-compose.yml      # mpd + mympd + ui services
├── .env.example            # PUID/PGID, audio group GID, host ports (copy to .env)
├── config/mpd.conf         # PulseAudio output, HTTP curl input, buffers
├── playlists/              # *.m3u station lists (edit freely)
└── state/                  # MPD database + UIs' state (gitignore me)
    ├── mpd/
    ├── mympd/
    └── ui/favorites.json
```

## Focused UI keyboard shortcuts

- `Space` — play/pause
- `←` / `→` — previous / next favorite
- `↑` / `↓` — volume ±5
- `/` or `s` — focus search box
