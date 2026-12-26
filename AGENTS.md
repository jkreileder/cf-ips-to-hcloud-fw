# cf-ips-to-hcloud-fw – Agent Instructions

## Quick Pitch

- CLI syncs Cloudflare IPv4/IPv6 CIDRs into Hetzner Cloud firewalls through
  official APIs.
- Python ≥3.11, src-layout package, Pydantic models; released to PyPI and Docker
  (linux/amd64 + arm64).

## Where Things Live

- `src/cf_ips_to_hcloud_fw/__main__.py` drives CLI: parse args → configure logging
  → fetch Cloudflare ranges → update firewalls.
- `cloudflare.py` wraps the Cloudflare SDK, validates with `CloudflareCIDRs`, and
  fails via `log_error_and_exit`.
- `firewall.py` edits Hetzner rules selected by `__CLOUDFLARE_IPS_*__` markers,
  then calls `client.firewalls.set_rules`; per-firewall API errors are recorded
  and the run continues, exiting non-zero at the end (see `ProjectOutcome`).
- `config.py` resolves `Project` models via `load_projects`: explicit `-c` file,
  else a default `config.yaml`, else `HCLOUD_TOKEN` + `HCLOUD_FIREWALLS` env vars
  (`_read_config` / `_read_config_from_env`); empty/invalid configs exit early.
- `models.py` defines Pydantic structures (`CloudflareCIDRs`, `Project`) used for
  validation and config.
- `custom_logging.py` handles logging setup and the error helpers: `log_error`
  (recoverable; logs and returns) and `log_error_and_exit` (logs then exits).
- Tests in `tests/` mirror modules with mocked SDK clients for fast runs.
- `.claude/skills/` holds the project skills (`cut-release`, `ship-changes`).

## Daily Flow

- `make venv` runs `uv sync --group dev --frozen` into `.venv/`; `make lint`,
  `make test` and `make build` re-sync first when `pyproject.toml` or `uv.lock`
  changes. The sync checks the locked deps against OSV's malware advisories, so
  it needs network access; set `UV_MALWARE_CHECK=0` to sync offline.
- `make lint` (ruff check, ruff format --check, ty) → `make test` (pytest,
  coverage ≥95%, writes `coverage.xml` + `htmlcov/`) → `make build` (`uv build`
  into a fresh `dist/`). `make` runs all three; `make check` runs lint + test.
- `make audit` runs `uv audit` against the lock file.
- `make clean` runs `git clean -xdf`, keeping only `config.yaml` and
  `.claude/settings.local.json`; it removes `.venv/` and all other untracked files.
- Run the CLI via `.venv/bin/cf-ips-to-hcloud-fw -c config.yaml`; `-d` enables
  debug logs, `-v` prints the packaged version. Config entries provide `token` +
  `firewalls` list.

## Dependency & Packaging Rules

- Dependencies live in `pyproject.toml`; `uv.lock` captures the resolved set. Use
  `make upgrade-deps` (`uv lock --upgrade`) for dependency bumps, and commit
  `uv.lock` only when it was changed on purpose.
- The Docker builder stage runs the same uv sync / lint / test / build steps;
  the final image installs from the lock file.
- `.dockerignore` whitelists the build context: `src/`, `tests/`, `LICENSE`,
  `pyproject.toml`, `README.md`, `uv.lock`. A file the image needs must be added
  there.
- `Dockerfile.rego` is a buildx build policy: every image the Dockerfile build
  pulls (base images, the `# syntax=` frontend, the SBOM generator) must come
  from its allowlisted repositories and be pinned by digest. A new image
  repository must be added there. The frontend and the SBOM generator must also
  be signed by Docker's builder, and so must BuildKit and binfmt, which
  `docker-build.yaml` checks against the policy before starting them. That
  workflow verifies the uv images with `gh attestation verify`; the Python images
  have no signature to check. `Dockerfile_test.rego` tests the policy: run
  `docker buildx policy test .` after changing it.

## CI & Quality Gates

- `python-package.yaml` runs uv sync / lint / test / build on CPython 3.11–3.15,
  writes test totals to the run summary, uploads coverage and test results to
  Codecov, and builds the attested release dist via `build-and-attest-dist.yaml`.
- `docker.yaml` builds the multi-arch image via `docker-build.yaml`, scans it
  (Docker Scout + Grype), signs it, and attaches SLSA provenance. `rescan.yaml`
  rescans the released `:1` image daily and after each release; a failed
  rescan starts `auto-release.yaml`.
- The registry write tokens (`DOCKERHUB_TOKEN`, `QUAY_TOKEN`,
  `DOCKERHUB_DESCRIPTION_TOKEN`) are secrets of the `registry` environment, which
  admits only `main` and `v*` tags. A job that uses one must name that environment.
- Scanner false positives are suppressed per exact package version: OpenVEX
  statements in `.vex/` for Scout, `.grype.yaml` for Grype. Each one records its
  removal condition (`.vex/README.md` for VEX); remove it once that holds.
  Issue #1584 tracks them all; update it whenever one is added or removed.
- The final image stays on Alpine 3.24 because Docker Scout reports no Alpine
  package CVEs for 3.25. `scout-alpine-check.yaml` tests that weekly and comments
  on #1584 once it changes; delete it when the image moves to 3.25.
- An issue that only reminds us to undo a workaround once an upstream condition
  holds (#1584, #1512) gets the `tracking` label, so it doesn't read as a bug.
- Also: CodeQL, dependency review, Scorecard, TruffleHog, pre-commit, PR-title
  check, Docker Hub description sync. GitHub's own Dependabot graph job feeds
  `uv.lock` to the dependency graph; a user-submitted snapshot would override it.
- `auto-release.yaml` opens a release PR (as a GitHub App, auto-merge on) when
  a rebuilt `:main` image fixes Grype findings that the released `:1` image
  still has; `auto-release-publish.yaml` tags the merged commit, waits for the
  publish runs, publishes the GitHub release, and opens the dev-cycle PR. The
  edits come from `.github/scripts/auto_release.py`. The `release` job of
  `auto-release.yaml` and the `publish` job of `auto-release-publish.yaml`
  run in the `release` environment (deployments restricted to `main`), which
  holds the App's private key. Before cutting a release by hand, check for an
  open `auto-release/*` PR.

## Commits & PRs

- Commits need a DCO sign-off (`git commit -s`) and a cryptographic signature
  (GPG/SSH); branch protection rejects unsigned commits.
- Commit messages and PR titles follow Conventional Commits
  (`<type>[optional scope]: <description>`), e.g. `chore(deps): bump ruff to
  v0.14.6`. Merges are squash-only, so the PR title becomes the commit on `main`.
- A change users or operators would notice (CLI behavior, the container image or
  how it is built, a security fix, anything breaking) adds a bullet to the
  `## [vX.Y.Z] – Unreleased` section of `CHANGELOG.md` in the same PR. Match the
  existing entries, with `**Security:**` and `**Breaking:**` prefixes where they
  apply. CI-only, docs-only and dev-tooling changes need no entry, and neither do
  Renovate PRs: dependency and base-image bullets are written at release time.
- Work that calls for a minor or major release also bumps the dev version in
  `pyproject.toml` (and `uv.lock`) to that release, e.g. `1.6.0.dev1`. Automated
  security releases only cut patches and stop at such a version.
- pre-commit hooks (`pre-commit install` or `prek install`) run ruff, ty, the
  uv lock check, gitleaks, markdownlint-cli2, actionlint, zizmor, the Renovate
  config validator, and basic file hygiene checks.

## Gotchas

- Make recipes run under `bash -eu -o pipefail`; avoid zshisms.
- Missing wheels or odd installs? Remove `.venv/` (or `make clean`) then
  rerun `make venv`.
- Preserve the `__CLOUDFLARE_IPS_*__` description tokens; firewall matching
  logic depends on them.
- When editing `README.md`, update the table of contents if you add, remove,
  or rename sections. The TOC is manually maintained and marked with
  `<!-- omit in toc -->` for the title.
- Markdown style: When creating or editing Markdown files, aim for a
  maximum line width of 100 characters and wrap prose at sentence boundaries
  where practical. Do not reflow code blocks, tables, YAML snippets, or long
  URLs — those can exceed the limit. markdownlint enforces the limit through
  `.markdownlint.json`.
