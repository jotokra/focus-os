.PHONY: check sanitize check-backend check-frontend test dev build-web build-macos build-android mcp-stdio sync

sync:
	cd backend && uv sync

sanitize:
	bash scripts/sanitize.sh

check-backend:
	cd backend && uv run ruff check src tests
	cd backend && uv run pyright
	cd backend && uv run pytest -q

check-frontend:
	@if [ -f frontend/pubspec.yaml ] && command -v flutter >/dev/null 2>&1; then \
		cd frontend && flutter analyze && flutter test; \
	else \
		echo "Skipping frontend check (Flutter not initialized yet)"; \
	fi

check: sanitize check-backend check-frontend

test: check

build-web:
	cd frontend && flutter build web --release

build-macos:
	cd frontend && flutter build macos --release

build-android:
	cd frontend && flutter build apk --release

dev:
	cd backend && uv run uvicorn focus_os.app:app --host 127.0.0.1 --port 7892 --reload

mcp-stdio:
	cd backend && uv run focus-os-mcp
