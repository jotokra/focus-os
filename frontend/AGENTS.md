# Focus OS Frontend (`frontend/AGENTS.md`)

Flutter Web PWA (and native-ready) ADHD cockpit client for Focus OS.

## Architecture (Feature-First MVVM)

- `lib/main.dart` — Enables path URL strategy (`usePathUrlStrategy()`) and mounts `FocusOsApp`.
- `lib/app.dart` — Dependency wiring (`ApiClient` → `HttpFocusRepository` → ViewModels), `GoRouter` (`StatefulShellRoute.indexedStack`), and dark/light theme mode toggle.
- `lib/data/`
  - `models/` — Immutable Dart models matching `backend/src/focus_os/models.py` (`fromJson` / `toJson`).
  - `services/api_client.dart` — HTTP JSON + multipart client with runtime `configure(...)` and `checkHealth()` (`/healthz`).
  - `services/http_client_factory.dart` — Conditional native `IOClient` allowing optional self-signed HTTPS strictly for local/private hosts (`localhost`, `.local`/`.lan`, RFC1918/CGNAT IPs — never public domains).
  - `services/server_config_service.dart` — Persistent server URL, local-TLS opt-in, and theme mode via `SharedPreferences`.
  - `services/photo_picker_service.dart` & `url_opener_service.dart` — Cross-platform `file_selector` and `url_launcher` wrappers across Web, macOS, Windows, Linux, Android, and iOS.
  - `services/speech_service.dart` — Conditional import exposing Web Speech API (`dart:js_interop`) on Web and a graceful stub on non-web/tests.
  - `repositories/focus_repository.dart` — Abstract `FocusRepository` interface + `HttpFocusRepository` implementation (cleanly swappable with a fake in tests).
- `lib/ui/core/`
  - `theme.dart` — Calm ADHD design tokens (`FocusColors` extension, soft charcoal-sage dark default + warm ivory light theme, 16px radii, 48x48dp tap targets).
  - `app_shell.dart` — Responsive shell (`NavigationRail` at `>= 840px`, bottom `NavigationBar` on mobile, `maxWidth: 1040` centered content).
  - `widgets/` — `CalmCard`, `TimeChip` (honest buffered durations), `AnimatedCheckButton`.
  - `lib/ui/features/`
    - `today/` — Collapsible Morning Briefing banner, Quick Win hero card, Top 3 priorities (max 3), Visual Calendar Timeline, Pomodoro / Body-Double Timer with check-in bar, and Did-Do List toggle (never shows pending to-dos).
    - `brain_dump/` — Frictionless capture canvas, voice dictation toggle, triaged plan preview, and recent dumps.
    - `vault/` — Hybrid/Exact/Semantic search over `~/Vault/`, reindex trigger, clean note reader, and Append Note dialog.
    - `documents/` — Multi-page photo drop-zone, crisp B&W scan toggle, drop-zone sync, and Scary-Letter triage cards (summary, deadline, 2-min Step 1 focus launcher, PDF viewer link, Vault badge) reachable via `/documents` without adding a 6th tab.
    - `ebay/` — Deterministic photo polish drop-zone, Before vs. After preview cards, editable title/price/description/shipping fields, price comps, and 1-tap `Approve & Publish` / `Save Draft` / `Reject` `A4` queue reachable via `/ebay` without adding a 6th tab.
    - `rituals/` — Scheduled agentic rituals (Morning Briefing, Evening Did-Do List, ADHD Tax Audit) with enable switches, Run Now, degraded/failed Retry, one-at-a-time ADHD Tax cancellation drafting into A4, briefing history, and Test Push nudges.
    - `approvals/` — `A4` Human-in-the-Loop approval queue with payload previews and 1-tap Approve/Reject.

## Verification Commands

Run inside `frontend/`:

```bash
flutter analyze              # Static analysis (must pass with 0 issues)
flutter test                 # Widget + ViewModel + WCAG a11y tests
flutter build web --release  # Builds frontend/build/web/index.html served by FastAPI
flutter build macos --release
flutter build apk --release
```

## See also

- `../AGENTS.md` — Repo-level Focus OS contract
- `../backend/src/focus_os/models.py` — Canonical Pydantic API schemas
