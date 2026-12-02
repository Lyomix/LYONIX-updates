"""Maintain platform-specific download aliases from the approved updater feeds."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
from urllib.parse import quote, urlparse, unquote

REPO = "Lyomix/LYONIX-updates"


def gh(*args):
    return subprocess.check_output(["gh", *args], text=True)


def api(path):
    return json.loads(gh("api", f"repos/{REPO}/{path}"))


def feed(name):
    import base64
    result = api(f"contents/{name}?ref=main")
    return json.loads(base64.b64decode(result["content"]))


def source_tag(manifest):
    url = urlparse(manifest["url"])
    prefix = f"/{REPO}/releases/download/"
    if url.scheme != "https" or url.netloc != "github.com" or not url.path.startswith(prefix):
        raise ValueError("Updater feed must point to a release in this repository")
    parts = url.path[len(prefix):].split("/")
    if len(parts) != 2 or not all(parts):
        raise ValueError("Invalid release asset URL")
    return unquote(parts[0]), unquote(parts[1])


def asset(release, name):
    matches = [a for a in release["assets"] if a["name"] == name and a["state"] == "uploaded" and a["size"] > 0]
    if len(matches) != 1:
        raise ValueError(f"Missing completed asset: {name}")
    return matches[0]


def validate_feed(manifest, release):
    _, name = source_tag(manifest)
    item = asset(release, name)
    if item["size"] != manifest["size"] or item.get("digest") != "sha256:" + manifest["sha256"]:
        raise ValueError("Release does not match the approved updater feed")


def sync(platform):
    manifests = [feed("update.json")] if platform == "windows" else [feed("update-macos-arm64.json"), feed("update-macos-x86_64.json")]
    tag, _ = source_tag(manifests[0])
    version = manifests[0]["version"]
    if any(source_tag(m)[0] != tag or m["version"] != version for m in manifests):
        raise ValueError("Mac feeds are not yet on the same release; keeping the previous download")
    release = api(f"releases/tags/{quote(tag, safe='')}")
    if release["draft"]:
        raise ValueError("Cannot publish a draft download")
    for manifest in manifests:
        validate_feed(manifest, release)
    name = "LYONIX-Setup.exe" if platform == "windows" else "LYONIX-macOS.pkg"
    source = asset(release, name)
    digest = source.get("digest", "")
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", digest):
        raise ValueError("Source installer has no SHA256 digest")
    alias = platform + "-latest"
    # Distinguish an absent alias from an authentication/network failure.
    listing = json.loads(gh("api", "--paginate", "--slurp", f"repos/{REPO}/releases?per_page=100"))
    existing = next((r for page in listing for r in page if r["tag_name"] == alias), None)
    if existing:
        current = next((a for a in existing["assets"] if a["name"] == name), None)
        if current and current.get("digest") == digest and current["size"] == source["size"] and not existing["draft"]:
            print(f"{platform}: already at {version}")
            return
    with tempfile.TemporaryDirectory() as directory:
        gh("release", "download", tag, "--repo", REPO, "--pattern", name, "--dir", directory)
        path = Path(directory) / name
        actual = hashlib.sha256(path.read_bytes()).hexdigest()
        if path.stat().st_size != source["size"] or "sha256:" + actual != digest:
            raise ValueError("Downloaded installer checksum mismatch; preserving existing alias")
        # Check again just before publishing in case another release finished meanwhile.
        latest = [feed("update.json")] if platform == "windows" else [feed("update-macos-arm64.json"), feed("update-macos-x86_64.json")]
        if latest != manifests:
            raise ValueError("Feeds changed while downloading; rerun against the latest release")
        notes = f"Fixed {platform} download link. Current version: {version}. Source: {release['html_url']}. Automatically maintained from the approved updater feeds; do not delete this alias during release cleanup."
        if not existing:
            gh("release", "create", alias, "--repo", REPO, "--draft", "--prerelease", "--latest=false", "--title", f"LYONIX {platform} — latest download", "--notes", notes)
        gh("release", "upload", alias, str(path), "--repo", REPO, "--clobber")
        drafts = json.loads(gh("api", "--paginate", "--slurp", f"repos/{REPO}/releases?per_page=100"))
        target = next(r for page in drafts for r in page if r["tag_name"] == alias)
        uploaded = asset(api(f"releases/{target['id']}"), name)
        if uploaded.get("digest") != digest or uploaded["size"] != source["size"]:
            raise ValueError("Alias upload verification failed")
        gh("release", "edit", alias, "--repo", REPO, "--draft=false", "--prerelease", "--latest=false", "--notes", notes)
        print(f"{platform}: published {version} at https://github.com/{REPO}/releases/download/{alias}/{name}")


if __name__ == "__main__":
    failures = []
    for platform in ("windows", "macos"):
        try:
            sync(platform)
        except Exception as error:
            failures.append(f"{platform}: {error}")
    if failures:
        raise SystemExit("\n".join(failures))
