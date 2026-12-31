---
id: p5-01
title: Native multi-platform Flutter packaging (macOS, Android, iOS, Windows, Linux) + Server Settings
status: done
lane: done
parent: root
depends_on: [p4-02]
parallel_safe: true
---
Upgrade `frontend/` for true native multi-platform operation: persisted Server Settings dialog with `/healthz` connection tester + optional native local-CA TLS override, official cross-platform `file_selector` & `url_launcher`, macOS/iOS Privacy Manifests & entitlements, Android user-CA `network_security_config.xml`, clean window titles on Windows/Linux, automated `.github/workflows/release-apps.yml` multi-platform build matrix, and verified release builds (`web`, `macos`, `apk`) on Apple Silicon.
