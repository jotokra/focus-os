---
id: p1-07
title: Flutter Web bundle, reverse proxy & daemon templates, and live smoke test
status: done
lane: done
parent: root
depends_on: [p1-01, p1-02, p1-05]
parallel_safe: false
---
Build release Flutter Web bundle served by FastAPI on `127.0.0.1:7892`, ship generic `ops/caddy/Caddyfile.example` + `ops/launchd/focus-os.plist.example`, and verify live HTTPS + REST + MCP + UI.
