"""Non-destructive incremental Obsidian Vault indexer, hybrid search, and path-jailed writer."""

from __future__ import annotations

import contextlib
import hashlib
import json
import math
import os
import re
import sqlite3
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml

from focus_os.config import Settings
from focus_os.db import Database
from focus_os.models import (
    VaultIndexStats,
    VaultNoteOut,
    VaultSearchHit,
    VaultSearchMode,
    VaultSearchResponse,
)

SKIP_DIRS: frozenset[str] = frozenset({".obsidian", ".trash", ".git", "node_modules"})
EMBED_DIM = 128
RRF_K = 60

_FRONTMATTER_RE = re.compile(r"\A---[ \t]*\r?\n(.*?)\r?\n---[ \t]*(?:\r?\n|\Z)", re.DOTALL)
_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*$")
_FENCE_RE = re.compile(r"^(```|~~~)")
_WORD_RE = re.compile(r"[A-Za-z0-9_]+")
_INLINE_TAG_RE = re.compile(r"(?<!\w)#([A-Za-z][A-Za-z0-9_/-]*)")
_MULTI_SPACE_RE = re.compile(r"\s+")
_STEM_SUFFIXES = (
    "ingly", "edly", "tion", "ment", "ness", "ing", "ies", "ied", "es", "ed", "ly", "s"
)


def _utc_now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _parse_frontmatter(text: str) -> tuple[dict[str, Any], str]:
    """Parse YAML frontmatter if present; gracefully fall back on malformed YAML."""
    match = _FRONTMATTER_RE.match(text)
    if not match:
        return {}, text
    raw_yaml = match.group(1)
    body = text[match.end() :]
    try:
        loaded = yaml.safe_load(raw_yaml)
    except yaml.YAMLError:
        return {}, text
    if not isinstance(loaded, dict):
        return {}, body
    normalized: dict[str, Any] = {str(k): _json_safe(v) for k, v in loaded.items()}
    return normalized, body


def _json_safe(value: Any) -> Any:
    """Convert YAML-loaded values (like date/datetime) into JSON-serializable primitives."""
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, list):
        return [_json_safe(item) for item in value]
    if isinstance(value, dict):
        return {str(k): _json_safe(v) for k, v in value.items()}
    return str(value)


def _extract_headings_and_h1(body: str) -> tuple[list[str], str | None]:
    """Extract ATX headings outside fenced code blocks and capture the first H1."""
    headings: list[str] = []
    first_h1: str | None = None
    in_fence = False
    for line in body.splitlines():
        if _FENCE_RE.match(line.lstrip()):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        match = _HEADING_RE.match(line)
        if not match:
            continue
        level = len(match.group(1))
        text = match.group(2).strip()
        headings.append(text)
        if level == 1 and first_h1 is None:
            first_h1 = text
    return headings, first_h1


def _extract_title(rel_path: str, frontmatter: dict[str, Any], first_h1: str | None) -> str:
    if first_h1:
        return first_h1
    fm_title = frontmatter.get("title")
    if isinstance(fm_title, str) and fm_title.strip():
        return fm_title.strip()
    return Path(rel_path).stem


def _extract_tags(frontmatter: dict[str, Any], body: str) -> list[str]:
    tags: list[str] = []
    seen: set[str] = set()

    def _add(raw: str) -> None:
        cleaned = raw.strip().lstrip("#")
        key = cleaned.lower()
        if cleaned and key not in seen:
            seen.add(key)
            tags.append(cleaned)

    fm_tags = frontmatter.get("tags")
    if isinstance(fm_tags, list):
        for item in fm_tags:
            if isinstance(item, str):
                _add(item)
    elif isinstance(fm_tags, str):
        for piece in re.split(r"[,;\s]+", fm_tags):
            _add(piece)

    in_fence = False
    for line in body.splitlines():
        if _FENCE_RE.match(line.lstrip()):
            in_fence = not in_fence
            continue
        if in_fence or _HEADING_RE.match(line):
            continue
        for match in _INLINE_TAG_RE.finditer(line):
            _add(match.group(1))

    return tags


def _build_excerpt(body: str, max_chars: int = 240) -> str:
    cleaned_lines: list[str] = []
    for line in body.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith(("```", "~~~")):
            continue
        stripped = re.sub(r"^#{1,6}\s+", "", stripped)
        stripped = stripped.replace("`", "")
        cleaned_lines.append(stripped)
    collapsed = _MULTI_SPACE_RE.sub(" ", " ".join(cleaned_lines)).strip()
    if len(collapsed) <= max_chars:
        return collapsed
    return collapsed[: max_chars - 3].rstrip() + "..."


def _stem_token(token: str) -> str:
    if len(token) <= 3:
        return token
    for suffix in _STEM_SUFFIXES:
        if token.endswith(suffix) and len(token) - len(suffix) >= 3:
            return token[: -len(suffix)]
    return token


def _hash_feature(vec: list[float], feature: str, weight: float, dim: int = EMBED_DIM) -> None:
    digest = hashlib.blake2b(feature.encode("utf-8"), digest_size=8).digest()
    raw = int.from_bytes(digest, "little")
    bucket = raw % dim
    sign = 1.0 if ((raw >> 32) & 1) == 0 else -1.0
    vec[bucket] += sign * weight


def embed_text(text: str, dim: int = EMBED_DIM) -> list[float]:
    """Build a deterministic local L2-normalized hashed word-stem + char-3gram embedding."""
    if not text or not text.strip():
        return [0.0] * dim

    normalized = _MULTI_SPACE_RE.sub(" ", text.lower()).strip()
    vec = [0.0] * dim

    tokens = _WORD_RE.findall(normalized)
    for tok in tokens:
        _hash_feature(vec, f"w:{tok}", 2.0, dim)
        stem = _stem_token(tok)
        if stem != tok:
            _hash_feature(vec, f"s:{stem}", 1.5, dim)

    # Bound character n-gram work on very large notes while keeping full signal on typical notes.
    char_source = normalized[:8000]
    padded = f" {char_source} "
    if len(padded) >= 3:
        for idx in range(len(padded) - 2):
            gram = padded[idx : idx + 3]
            if gram.strip():
                _hash_feature(vec, f"c:{gram}", 0.5, dim)

    norm = math.sqrt(sum(v * v for v in vec))
    if norm <= 1e-12:
        return [0.0] * dim
    return [round(v / norm, 6) for v in vec]


def _cosine_similarity(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    return sum(x * y for x, y in zip(a, b, strict=True))


def _sanitize_fts_query(query: str) -> str:
    """Turn arbitrary user punctuation/text into a safe SQLite FTS5 MATCH expression."""
    tokens = _WORD_RE.findall(query.lower())
    seen: set[str] = set()
    parts: list[str] = []
    for tok in tokens:
        if tok in seen:
            continue
        seen.add(tok)
        parts.append(f'"{tok}"*')
    return " OR ".join(parts)


class VaultService:
    """Incremental non-destructive indexer, hybrid search, and jailed note writer for ~/Vault."""

    def __init__(self, db: Database, settings: Settings) -> None:
        self.db = db
        self.settings = settings
        self.vault_path = settings.vault_path

    def _resolve_safe_path(self, rel_path: str, *, allow_missing: bool = False) -> tuple[Path, str]:
        """Validate a relative path stays strictly inside the vault root and outside skip dirs."""
        if not rel_path or not rel_path.strip():
            raise ValueError("Vault path must not be empty.")
        if "\x00" in rel_path:
            raise ValueError("Vault path contains invalid null byte.")

        normalized = rel_path.strip().replace("\\", "/")
        if normalized.startswith("/") or re.match(r"^[A-Za-z]:", normalized):
            raise ValueError("Absolute paths are not allowed; use a vault-relative path.")

        raw_parts = [p for p in normalized.split("/") if p != ""]
        if not raw_parts:
            raise ValueError("Vault path must point to a file.")

        clean_parts: list[str] = []
        for part in raw_parts:
            if part == "..":
                raise ValueError("Path traversal ('..') is not allowed.")
            if part == ".":
                continue
            if part in SKIP_DIRS:
                raise ValueError(f"Access to restricted directory '{part}' is not allowed.")
            clean_parts.append(part)

        if not clean_parts:
            raise ValueError("Vault path must point to a file.")

        vault_root = self.vault_path.resolve(strict=False)
        candidate = vault_root.joinpath(*clean_parts)
        resolved = candidate.resolve(strict=False)

        if not resolved.is_relative_to(vault_root) or resolved == vault_root:
            raise ValueError("Resolved path escapes vault root.")

        resolved_rel = resolved.relative_to(vault_root)
        for part in resolved_rel.parts:
            if part in SKIP_DIRS:
                raise ValueError(f"Resolved path enters restricted directory '{part}'.")

        if not allow_missing and not resolved.exists():
            raise FileNotFoundError(f"Note not found: {'/'.join(clean_parts)}")

        return resolved, "/".join(clean_parts)

    def _index_single(
        self,
        conn: sqlite3.Connection,
        abs_path: Path,
        rel_path: str,
        mtime: float,
        existing: dict[str, tuple[str, float]] | None = None,
    ) -> bool:
        """Index one markdown note if new or changed; returns True when content was re-indexed."""
        if existing is not None and rel_path in existing:
            prev_sha, prev_mtime = existing[rel_path]
            if prev_mtime == mtime:
                return False
        else:
            prev_sha = None

        raw_bytes = abs_path.read_bytes()
        sha256 = hashlib.sha256(raw_bytes).hexdigest()
        if prev_sha is not None and prev_sha == sha256:
            conn.execute(
                "UPDATE vault_index SET mtime = ? WHERE rel_path = ?",
                (mtime, rel_path),
            )
            return False

        text = raw_bytes.decode("utf-8", errors="replace")
        frontmatter, body = _parse_frontmatter(text)
        headings, first_h1 = _extract_headings_and_h1(body)
        title = _extract_title(rel_path, frontmatter, first_h1)
        tags = _extract_tags(frontmatter, body)
        excerpt = _build_excerpt(body)
        word_count = len(body.split())
        embed_source = f"{title}\n{' '.join(tags)}\n{' '.join(headings)}\n{body}"
        embedding = embed_text(embed_source)
        indexed_at = _utc_now()

        conn.execute(
            """
            INSERT INTO vault_index (
                rel_path, title, sha256, mtime, word_count,
                frontmatter_json, headings_json, excerpt, embedding_json, indexed_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(rel_path) DO UPDATE SET
                title = excluded.title,
                sha256 = excluded.sha256,
                mtime = excluded.mtime,
                word_count = excluded.word_count,
                frontmatter_json = excluded.frontmatter_json,
                headings_json = excluded.headings_json,
                excerpt = excluded.excerpt,
                embedding_json = excluded.embedding_json,
                indexed_at = excluded.indexed_at
            """,
            (
                rel_path,
                title,
                sha256,
                mtime,
                word_count,
                json.dumps(frontmatter, ensure_ascii=False),
                json.dumps(headings, ensure_ascii=False),
                excerpt,
                json.dumps(embedding),
                indexed_at,
            ),
        )
        conn.execute("DELETE FROM vault_fts WHERE rel_path = ?", (rel_path,))
        conn.execute(
            "INSERT INTO vault_fts (rel_path, title, tags, body) VALUES (?, ?, ?, ?)",
            (rel_path, title, " ".join(tags), body),
        )
        return True

    def reindex(self) -> VaultIndexStats:
        """Incrementally index all *.md files under settings.vault_path and prune removed files."""
        start = time.perf_counter()
        updated_count = 0
        removed_count = 0

        with self.db.connect() as conn:
            rows = conn.execute("SELECT rel_path, sha256, mtime FROM vault_index").fetchall()
            existing: dict[str, tuple[str, float]] = {
                str(row["rel_path"]): (str(row["sha256"]), float(row["mtime"])) for row in rows
            }
            seen: set[str] = set()

            if self.vault_path.exists() and self.vault_path.is_dir():
                vault_root = self.vault_path.resolve(strict=False)
                for dirpath, dirnames, filenames in os.walk(self.vault_path, followlinks=False):
                    dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
                    current_dir = Path(dirpath)
                    for filename in sorted(filenames):
                        if not filename.lower().endswith(".md"):
                            continue
                        candidate = current_dir / filename
                        try:
                            rel_raw = candidate.relative_to(self.vault_path).as_posix()
                            resolved, rel_posix = self._resolve_safe_path(rel_raw)
                        except (ValueError, FileNotFoundError):
                            continue
                        if not resolved.is_relative_to(vault_root) or not resolved.is_file():
                            continue
                        seen.add(rel_posix)
                        try:
                            mtime = resolved.stat().st_mtime
                        except OSError:
                            continue
                        if self._index_single(conn, resolved, rel_posix, mtime, existing):
                            updated_count += 1

            removed_paths = [path for path in existing if path not in seen]
            for path in removed_paths:
                conn.execute("DELETE FROM vault_index WHERE rel_path = ?", (path,))
                conn.execute("DELETE FROM vault_fts WHERE rel_path = ?", (path,))
                removed_count += 1

            total = int(conn.execute("SELECT COUNT(*) FROM vault_index").fetchone()[0])

        duration_ms = round((time.perf_counter() - start) * 1000.0, 2)
        return VaultIndexStats(
            vault_path=str(self.vault_path),
            indexed_count=total,
            updated_count=updated_count,
            removed_count=removed_count,
            duration_ms=duration_ms,
        )

    def _ensure_indexed(self) -> int:
        with self.db.connect() as conn:
            total = int(conn.execute("SELECT COUNT(*) FROM vault_index").fetchone()[0])
        if total == 0 and self.vault_path.exists():
            stats = self.reindex()
            return stats.indexed_count
        return total

    def search(
        self,
        query: str,
        mode: VaultSearchMode = "hybrid",
        limit: int = 10,
    ) -> VaultSearchResponse:
        """Search indexed notes using FTS5 BM25, local semantic cosine, or hybrid RRF."""
        total_indexed = self._ensure_indexed()
        capped_limit = max(1, min(limit, 100))
        cleaned_query = query.strip()
        if not cleaned_query or total_indexed == 0:
            return VaultSearchResponse(
                query=query,
                mode=mode,
                total_indexed=total_indexed,
                hits=[],
            )

        candidate_limit = max(capped_limit * 5, 50)
        fts_ranked: list[tuple[str, float]] = []
        sem_ranked: list[tuple[str, float]] = []

        with self.db.connect() as conn:
            if mode in ("fts", "hybrid"):
                fts_expr = _sanitize_fts_query(cleaned_query)
                if fts_expr:
                    try:
                        fts_rows = conn.execute(
                            """
                            SELECT rel_path, bm25(vault_fts) AS rank
                            FROM vault_fts
                            WHERE vault_fts MATCH ?
                            ORDER BY rank ASC
                            LIMIT ?
                            """,
                            (fts_expr, candidate_limit),
                        ).fetchall()
                        fts_ranked = [
                            (str(r["rel_path"]), round(-float(r["rank"]), 6)) for r in fts_rows
                        ]
                    except sqlite3.OperationalError:
                        fts_ranked = []

            if mode in ("semantic", "hybrid"):
                query_vec = embed_text(cleaned_query)
                emb_rows = conn.execute(
                    "SELECT rel_path, embedding_json FROM vault_index"
                ).fetchall()
                scored_sem: list[tuple[str, float]] = []
                for row in emb_rows:
                    try:
                        doc_vec = json.loads(str(row["embedding_json"]))
                    except (json.JSONDecodeError, TypeError):
                        continue
                    if not isinstance(doc_vec, list):
                        continue
                    sim = _cosine_similarity(query_vec, [float(v) for v in doc_vec])
                    if sim > 0.0:
                        scored_sem.append((str(row["rel_path"]), round(sim, 6)))
                scored_sem.sort(key=lambda item: item[1], reverse=True)
                sem_ranked = scored_sem[:candidate_limit]

            if mode == "fts":
                final_ranked = fts_ranked[:capped_limit]
            elif mode == "semantic":
                final_ranked = sem_ranked[:capped_limit]
            else:
                rrf_scores: dict[str, float] = {}
                for rank_idx, (rel_path, _score) in enumerate(fts_ranked, start=1):
                    rrf_scores[rel_path] = rrf_scores.get(rel_path, 0.0) + 1.0 / (RRF_K + rank_idx)
                for rank_idx, (rel_path, _score) in enumerate(sem_ranked, start=1):
                    rrf_scores[rel_path] = rrf_scores.get(rel_path, 0.0) + 1.0 / (RRF_K + rank_idx)
                final_ranked = sorted(
                    ((path, round(score, 6)) for path, score in rrf_scores.items()),
                    key=lambda item: item[1],
                    reverse=True,
                )[:capped_limit]

            if not final_ranked:
                return VaultSearchResponse(
                    query=query,
                    mode=mode,
                    total_indexed=total_indexed,
                    hits=[],
                )

            paths = [p for p, _ in final_ranked]
            placeholders = ",".join("?" for _ in paths)
            meta_rows = conn.execute(
                f"""
                SELECT rel_path, title, excerpt, frontmatter_json, headings_json
                FROM vault_index
                WHERE rel_path IN ({placeholders})
                """,
                paths,
            ).fetchall()
            meta_map = {str(r["rel_path"]): r for r in meta_rows}

        hits: list[VaultSearchHit] = []
        for rel_path, score in final_ranked:
            meta = meta_map.get(rel_path)
            if meta is None:
                continue
            try:
                frontmatter = json.loads(str(meta["frontmatter_json"]))
            except json.JSONDecodeError:
                frontmatter = {}
            try:
                headings = json.loads(str(meta["headings_json"]))
            except json.JSONDecodeError:
                headings = []
            hits.append(
                VaultSearchHit(
                    rel_path=rel_path,
                    title=str(meta["title"]),
                    score=score,
                    excerpt=str(meta["excerpt"]),
                    frontmatter=frontmatter if isinstance(frontmatter, dict) else {},
                    headings=headings if isinstance(headings, list) else [],
                )
            )

        return VaultSearchResponse(
            query=query,
            mode=mode,
            total_indexed=total_indexed,
            hits=hits,
        )

    def read_note(self, rel_path: str) -> VaultNoteOut:
        """Read a markdown note strictly inside settings.vault_path."""
        abs_path, clean_rel = self._resolve_safe_path(rel_path, allow_missing=False)
        if not abs_path.is_file():
            raise FileNotFoundError(f"Note not found: {clean_rel}")
        content = abs_path.read_text(encoding="utf-8", errors="replace")
        frontmatter, body = _parse_frontmatter(content)
        _, first_h1 = _extract_headings_and_h1(body)
        title = _extract_title(clean_rel, frontmatter, first_h1)
        return VaultNoteOut(
            rel_path=clean_rel,
            title=title,
            content=content,
            frontmatter=frontmatter,
            word_count=len(body.split()),
        )

    def append_note(
        self,
        rel_path: str,
        markdown: str,
        heading: str | None = None,
    ) -> VaultNoteOut:
        """Atomically append markdown (optionally under ## heading) and immediately re-index."""
        abs_path, clean_rel = self._resolve_safe_path(rel_path, allow_missing=True)
        vault_root = self.vault_path.resolve(strict=False)
        abs_path.parent.mkdir(parents=True, exist_ok=True)
        if not abs_path.parent.resolve(strict=False).is_relative_to(vault_root):
            raise ValueError("Resolved parent directory escapes vault root.")

        existing = (
            abs_path.read_text(encoding="utf-8", errors="replace") if abs_path.exists() else ""
        )
        snippet = markdown.strip("\n")
        clean_heading = re.sub(r"^#{1,6}\s*", "", heading).strip() if heading else ""

        if clean_heading:
            new_content = _insert_under_heading(existing, clean_heading, snippet)
        elif not existing:
            new_content = f"{snippet}\n"
        else:
            sep = "\n" if existing.endswith("\n\n") else "\n\n"
            new_content = f"{existing}{sep}{snippet}\n"

        tmp_path: str | None = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=str(abs_path.parent),
                prefix=".focus_os_",
                suffix=".tmp",
                delete=False,
            ) as tmp:
                tmp_path = tmp.name
                tmp.write(new_content)
                tmp.flush()
                os.fsync(tmp.fileno())
            os.replace(tmp_path, abs_path)
            tmp_path = None
        finally:
            if tmp_path is not None:
                with contextlib.suppress(OSError):
                    os.unlink(tmp_path)

        if clean_rel.lower().endswith(".md"):
            mtime = abs_path.stat().st_mtime
            with self.db.connect() as conn:
                self._index_single(conn, abs_path, clean_rel, mtime, existing=None)

        frontmatter, body = _parse_frontmatter(new_content)
        _, first_h1 = _extract_headings_and_h1(body)
        title = _extract_title(clean_rel, frontmatter, first_h1)
        return VaultNoteOut(
            rel_path=clean_rel,
            title=title,
            content=new_content,
            frontmatter=frontmatter,
            word_count=len(body.split()),
        )

    def recent_notes(self, limit: int = 10) -> list[dict[str, Any]]:
        """Return the most recently indexed vault notes (for MCP resource focus://vault/recent)."""
        self._ensure_indexed()
        capped = max(1, min(limit, 50))
        with self.db.connect() as conn:
            rows = conn.execute(
                """
                SELECT rel_path, title, excerpt, word_count, frontmatter_json,
                       headings_json, mtime, indexed_at
                FROM vault_index
                ORDER BY indexed_at DESC, mtime DESC
                LIMIT ?
                """,
                (capped,),
            ).fetchall()

        results: list[dict[str, Any]] = []
        for row in rows:
            try:
                frontmatter = json.loads(str(row["frontmatter_json"]))
            except json.JSONDecodeError:
                frontmatter = {}
            try:
                headings = json.loads(str(row["headings_json"]))
            except json.JSONDecodeError:
                headings = []
            results.append(
                {
                    "rel_path": str(row["rel_path"]),
                    "title": str(row["title"]),
                    "excerpt": str(row["excerpt"]),
                    "word_count": int(row["word_count"]),
                    "frontmatter": frontmatter if isinstance(frontmatter, dict) else {},
                    "headings": headings if isinstance(headings, list) else [],
                    "mtime": float(row["mtime"]),
                    "indexed_at": str(row["indexed_at"]),
                }
            )
        return results


def _insert_under_heading(existing: str, heading: str, snippet: str) -> str:
    """Append markdown under `## {heading}`, creating the section if missing."""
    if not existing:
        return f"## {heading}\n\n{snippet}\n"

    heading_pattern = re.compile(rf"^(##)\s+{re.escape(heading)}\s*$", re.MULTILINE)
    match = heading_pattern.search(existing)
    if not match:
        sep = "\n" if existing.endswith("\n\n") else "\n\n"
        return f"{existing}{sep}## {heading}\n\n{snippet}\n"

    section_start = match.end()
    next_heading = re.search(r"^#{1,2}\s+", existing[section_start:], re.MULTILINE)
    if next_heading:
        insert_pos = section_start + next_heading.start()
        before = existing[:insert_pos].rstrip("\n")
        after = existing[insert_pos:].lstrip("\n")
        return f"{before}\n{snippet}\n\n{after}"

    base = existing.rstrip("\n")
    return f"{base}\n{snippet}\n"
