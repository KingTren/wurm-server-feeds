# Wurm server feeds archive

A central, read-only archive of the official Wurm Online server announcement
feeds (settlements founded and disbanded, uniques slain, rifts, missions and
other server announcements).

Each Wurm Online game server publishes its announcements at
`https://<server>.game.wurmonline.com/battles/server_feed.xml`. A feed keeps
only its last 50 messages and is cleared when the server restarts. This
repository checks every configured feed once every 5 minutes with a GitHub
Actions workflow and keeps the messages, so tools can read a longer history
from one place instead of every user polling the game servers.

Server list: <https://www.wurmpedia.com/index.php/Server_types#Server_Information_Links>

## Reading the data

Raw files (branch `main`):

- Index of all servers: <https://raw.githubusercontent.com/KingTren/wurm-server-feeds/main/data/index.json>
- One server: `https://raw.githubusercontent.com/KingTren/wurm-server-feeds/main/data/<server>.json`
  (for example <https://raw.githubusercontent.com/KingTren/wurm-server-feeds/main/data/cadence.json>)

Please don't download more often than every 5 minutes; GitHub's raw CDN caches
responses for a few minutes anyway.

### `data/<server>.json`

```json
{
  "server": "cadence",
  "updated": 1797050787,
  "messages": [
    {"time": 1797015295, "text": "The settlement of Bruderlem has just been disbanded by Kaschnur."}
  ]
}
```

- `server`: server name (lowercase).
- `updated`: Unix time (seconds, UTC) when this server's stored messages last changed.
- `messages`: newest first, de-duplicated on (`time`, `text`). At most 365 days
  or 20,000 messages are kept per server.
  - `time`: Unix time (seconds, UTC), as published by the server.
  - `text`: the announcement text, exactly as published by the server.

### `data/index.json`

```json
{
  "updated": 1797050787,
  "servers": {
    "cadence": {
      "url": "https://cadence.game.wurmonline.com/battles/server_feed.xml",
      "ok": true,
      "last_success": 1797050787,
      "last_attempt": 1797050787,
      "count": 15
    }
  }
}
```

- `updated`: Unix time (seconds, UTC) of the latest archive run.
- `last_success`: Unix time (seconds, UTC) of the last successful fetch of that server (`null` if never).
- `count`: number of stored messages for that server.
- `ok`: whether the latest fetch of that server succeeded. A failed fetch keeps
  the previously stored messages and adds an `error` field.

## Configuration

`servers.json` maps each server name to its feed URL. If a server hostname
changes, edit the URL there.

## Schedule

GitHub runs scheduled workflows on a best-effort basis, so runs can start late.
Because each feed holds its last 50 messages, occasional delays do not lose
announcements unless a server posts more than 50 between two successful runs.

## Data and license

The message text in `data/` is Wurm Online server data, published by the game
servers.

The code in this repository is Copyright (c) 2026 TheArchitect. All rights
reserved. See `LICENSE`.

This is a fan-made project and is not affiliated with or endorsed by the makers
of Wurm Online.
