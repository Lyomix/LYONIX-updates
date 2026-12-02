# Fixed installer downloads

- Windows: https://github.com/Lyomix/LYONIX-updates/releases/download/windows-latest/LYONIX-Setup.exe
- Mac (combined installer): https://github.com/Lyomix/LYONIX-updates/releases/download/macos-latest/LYONIX-macOS.pkg

Use these URLs in the website buttons. Payment URLs are unchanged.

The sync-downloads workflow follows the approved update feeds on main. Windows and Mac can ship independently. The Mac combined installer is promoted only when both architecture feeds refer to the same published release. All referenced feed assets and installer SHA256 digests are checked before promotion. A partial Mac release leaves the previous Mac download in place and reports a failed workflow for investigation.

Publishing must update update.json (Windows) or both update-macos-*.json files (Mac) with a token that triggers push workflows, such as the existing RELEASE_REPO_TOKEN. If a future publisher uses GITHUB_TOKEN for these commits, explicitly invoke the sync-downloads workflow with workflow_dispatch afterwards, because GitHub suppresses recursive push workflow triggers from GITHUB_TOKEN.

The aliases windows-latest and macos-latest are marked as prereleases solely to keep them out of GitHub's repository-wide latest release selection. Their contents follow the approved updater feeds, including the currently approved Mac prerelease. Keep these two alias releases during cleanup. Never use them in updater manifests, which retain versioned URLs and checksums.

No desktop rebuild or version bump is required. The sync job uploads existing installers without modifying their bytes. Updating an existing alias briefly replaces its asset; retry a download if it happens during that replacement.
