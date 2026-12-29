"""Check tracked Markdown inline links and ATX headings offline with Python 3.11+ and Git."""

import argparse
from collections import Counter
from functools import cache
from html import unescape
import os
from pathlib import Path, PurePosixPath
import posixpath
import re
import subprocess
from urllib.parse import unquote, urlsplit


ROOT = Path(__file__).resolve().parents[1]
REPO = re.compile(r"/qayshp/hum-local/(blob|tree|commit)/(main|[a-fA-F0-9]{7,40})(?:/(.*))?")
LINK = re.compile(r"\]\(((?:[^()]|\([^()]*\))*)\)")


class LinkError(Exception):
    """Only these diagnostics are safe to print without exposing the URL or content."""


@cache
def git(*args):
    # Partial clones can otherwise fetch missing objects on demand.
    result = subprocess.run(
        ["git", *args], cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        env=dict(os.environ, GIT_NO_LAZY_FETCH="1", GIT_ALLOW_PROTOCOL=""),
    )
    return result.stdout if result.returncode == 0 else None


def prose(text):
    """Omit fenced examples from link and heading checks."""
    fence = None
    for number, line in enumerate(text.splitlines(), 1):
        marker = re.match(r"\s*(`{3,}|~{3,})", line)
        if fence:
            if marker and marker[1].startswith(fence) and not line[marker.end():].strip():
                fence = None
        elif marker:
            fence = marker[1]
        else:
            yield number, line


@cache
def headings(text):
    slugs = set()
    for _, line in prose(text):
        heading = re.match(r"^ {0,3}#{1,6}\s+(.+)", line)
        if not heading:
            continue
        title = re.sub(r"\[(.*?)\]\([^)]*\)", r"\1", heading[1])
        title = re.sub(r"\s+#+$", "", unescape(title).strip())
        base = re.sub(r"[^\w -]", "", title.lower()).replace(" ", "-")
        slug = base
        suffix = 1
        while slug in slugs:
            slug = f"{base}-{suffix}"
            suffix += 1
        slugs.add(slug)
    return slugs


def local_file(name):
    path = (ROOT / name).resolve()
    if not path.is_relative_to(ROOT):
        raise LinkError("path leaves checkout")
    return path


def check_fragment(path, fragment, data):
    if data is None:
        raise LinkError("pinned content unavailable locally")
    lines = re.fullmatch(r"L([0-9]+)(?:-L([0-9]+))?", fragment)
    if lines:
        if not 1 <= int(lines[1]) <= int(lines[2] or lines[1]) <= len(data.splitlines()):
            raise LinkError("line range outside file")
    elif not path.lower().endswith(".md") or fragment not in headings(data.decode()):
        raise LinkError("missing heading")


def check_link(source, href, targets, history, counts):
    # Allow an optional title after a destination, and angle brackets for spaces.
    destination = re.fullmatch(r"""(?:<([^>]+)>|(\S*))(?:\s+(?:"[^"]*"|'[^']*'|\(.*\)))?""", href.strip())
    if not destination:
        raise LinkError("invalid link destination")
    url = urlsplit(unescape(destination[1] or destination[2]))
    path, fragment = unquote(url.path), unquote(url.fragment)
    revision = kind = None
    if url.scheme or url.netloc:
        match = REPO.fullmatch(path) if url.netloc.lower() == "github.com" else None
        if not match:
            counts["external"] += 1
            return
        kind, ref, path = match.groups()
        path = path or "."
        if ref == "main":
            counts["main"] += 1
        elif history:
            revision = ref
            counts["history"] += 1
        else:
            counts["skipped"] += 1
            return
    else:
        counts["relative"] += 1
        # build_windows_bundle.ps1 copies only this guide to the root as Read me.md.
        if source == "docs/windows-quickstart.md" and path:
            raise LinkError("packaged Windows guide needs a full URL or same-page anchor")
        path = posixpath.join(posixpath.dirname(source), path) if path else source

    path = posixpath.normpath(path)
    if path.startswith("/") or ".." in PurePosixPath(path).parts or "\\" in path or ":" in path:
        raise LinkError("invalid path or traversal outside repository")
    if revision:
        if (git("cat-file", "-t", revision) or b"").strip() != b"commit":
            raise LinkError("commit missing or ambiguous locally, check history and revision")
        if kind == "commit":
            return
        obj = f"{revision}:{'' if path == '.' else path}"
        if (git("cat-file", "-t", obj) or b"").strip() != kind.encode():
            raise LinkError("pinned target missing locally or wrong type")
    elif path not in targets or not local_file(path).exists():
        raise LinkError("missing or untracked target")
    elif kind and (kind == "tree") != local_file(path).is_dir():
        raise LinkError("main target has wrong type")

    if fragment:
        counts["fragments"] += 1
        data = git("cat-file", "blob", obj) if revision else local_file(path).read_bytes()
        check_fragment(path, fragment, data)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--history", action="store_true", help="also verify pinned links using local Git objects")
    history = parser.parse_args().history
    try:
        files = git("ls-files", "-z")
    except OSError:
        parser.error("Git is required")
    if files is None:
        parser.error("cannot list tracked files with Git")
    tracked = set(files.decode().split("\0")) - {""}
    targets = tracked | {str(p) for name in tracked for p in PurePosixPath(name).parents}
    docs = sorted(name for name in tracked if name.lower().endswith(".md"))
    counts = Counter()
    for source in docs:
        try:
            text = local_file(source).read_text(encoding="utf-8")
        except (LinkError, OSError, ValueError, RuntimeError):
            print(f"{source}: cannot read tracked Markdown inside checkout")
            counts["errors"] += 1
            continue
        for number, line in prose(text):
            line = re.sub(r"(`+).*?\1", "", line)
            for index, match in enumerate(LINK.finditer(line), 1):
                try:
                    check_link(source, match[1], targets, history, counts)
                except (LinkError, OSError, RuntimeError, ValueError) as exc:
                    message = str(exc) if isinstance(exc, LinkError) else "cannot parse link or read content"
                    print(f"{source}:{number} link {index}: {message}")
                    counts["errors"] += 1
    print(f"{len(docs)} Markdown files, {counts['relative']} relative links, "
          f"{counts['main']} main links against checkout, {counts['history']} pinned links, "
          f"{counts['fragments']} fragments, {counts['errors']} errors")
    print(f"Skipped {counts['external']} external links and {counts['skipped']} pinned links.")
    return int(bool(counts["errors"]))


if __name__ == "__main__":
    raise SystemExit(main())
