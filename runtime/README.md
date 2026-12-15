# Locked Linux runtime candidate

Run `bash runtime/qualify.sh` from the repository root on Linux with Docker.
The build uses only the allowlisted runtime context, verifies the binary and lock
hashes, installs the frozen graph without lifecycle scripts, and generates the
Anthropic max20/OpenAI profile without credentials. APT uses signed, dated Debian
and security snapshots. The image contains `os-packages.tsv` and `inputs.sha256`.
The trusted `system` stage contains only that pinned base and signed snapshot
packages. The scanner verifies that its layer IDs are the runtime image's exact
prefix, then scans every additional layer, including subsequently deleted files.
Distro documentation/binaries are outside this secret scan; added runtime inputs,
dependencies, templates, credentials and image metadata remain checked.

The smoke uses a fresh non-root HOME, read-only root/config/dependencies, a
240-second deadline, and an isolated network with a metadata-only egress proxy.
The image opts out of telemetry and disables OpenCode catalogue refreshes, using
its bundled model snapshot; the egress allowlist remains metadata-only.
Synthetic provider keys exercise health, provider discovery, session creation and
OMO provider caches; they do not qualify real inference or a consumer verdict.
Those checks belong to the subsequent integration/canary PRs.

PRs build and check candidates without registry write access. Trusted main CI
publishes the tested image bytes and emits a digest only after an anonymous pull.
The first push creates a private GHCR package: an org owner must change its
visibility to public in the UI and rerun CI. No consumer selects this candidate
until later release qualification. Maintainer: Gabor Meszaros; backup: Jason Kölker.
