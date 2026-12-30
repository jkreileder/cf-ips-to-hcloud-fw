---
name: cut-release
description: 'Cut a new release of cf-ips-to-hcloud-fw. Use when asked to release, cut a release, bump the version, tag a release, ship a version, or publish to PyPI/Docker. Bumps the version in pyproject.toml, finalizes the CHANGELOG entry, builds locally, commits (DCO sign-off + GPG-signed), creates a signed annotated v* tag, and pushes so CI builds, signs, and publishes to PyPI/Docker and drafts the GitHub release.'
argument-hint: 'Target version (e.g. 1.3.0) or bump type (major/minor/patch)'
---

# Cut a Release

Releases are **tag-driven**: pushing a `v*` tag triggers CI
(`python-package.yaml` + `docker.yaml`) to build, lint, test, sign, publish to
PyPI + TestPyPI, build multi-arch Docker images, and **draft** a GitHub release.
Your job here is the local prep (via a PR, since `main` is protected) + the tag.

Security-only releases normally happen without this skill.
`auto-release.yaml` opens a release PR as the release App when a rebuilt `:main` image fixes
Grype findings that the released `:1` image still has.
`auto-release-publish.yaml` then tags the merge, publishes, and opens the dev-cycle PR.
Both make the same edits as the steps below, through `.github/scripts/auto_release.py`.
Use this skill for releases the automation doesn't cover: features, majors/minors, or a security
release you want out before the next daily run.

## When to Use

- "Release 1.3.0", "cut a release", "bump the version and tag"
- "Ship a new version", "publish to PyPI"

## Prerequisites (verify, don't assume)

- Clean working tree, and `main` up to date with `origin/main`.
- **`main` is protected: direct pushes are rejected.** All commits (the release
  bump and the post-release dev-cycle bump) MUST land via a PR that is merged.
  Only the tag is pushed directly to a ref.
- Commit/tag signing configured (this repo requires verified signatures + DCO).
  Check `git config --get commit.gpgsign`; tags are signed with `git tag -s`.
- `gh` CLI authenticated (used to open the PR and view/publish the draft release).
- **No automated release in flight.** Both paths would claim the same next version.
  Check for an open release or dev-cycle PR from the automation:

  ```bash
  gh pr list --state open --limit 500 --json number,headRefName,url \
    --jq '.[] | select(.headRefName | startswith("auto-release/")
      or startswith("auto-dev-cycle/"))'
  ```

  If one is open, let it finish, or ask the user before closing it.
  Also make sure no publish run is active. Every push to main starts a (skipped) run of that
  workflow, so filter by status instead of looking at the latest run:

  ```bash
  gh run list --workflow auto-release-publish.yaml --limit 100 --json status,url \
    --jq '.[] | select(.status != "completed")'
  ```

## Procedure

### 1. Determine the target version

Read the current version:

```bash
grep '^version = ' pyproject.toml
```

- The dev version looks like `1.3.0.dev1` → the release version is `1.3.0`.
- Otherwise apply the requested bump (`major`/`minor`/`patch`) per SemVer.
- The version must sort after the highest existing `v*` tag
  (`git tag --list 'v*' --sort=-v:refname | head -1`, after `git fetch --tags`).
  An automated release may have tagged past `pyproject.toml`'s dev version, and a version whose
  publish failed is burned (step 8b).
- Confirm the chosen version with the user if it isn't explicit.

### 2. Pre-flight checks

```bash
git switch main && git pull --ff-only
git status                      # must be clean
make lint && make test          # gates must pass
```

### 3. Bump the version

Edit `pyproject.toml` `version = "..."` to the release version (drop any
`.devN` suffix). This is the single source of truth (`uv_build` reads it).

`uv.lock` records the project's own version too, and neither `uv build` nor
`uv sync` refreshes it — they install the new version while leaving the lock
pinned at the old one. Run `uv lock` explicitly and commit the result:

```bash
uv lock
grep -A1 'name = "cf-ips-to-hcloud-fw"' uv.lock   # must show the release version
```

Skip this and the `uv-lock` pre-commit hook fails at `git commit` time, after
you have already staged everything.

### 4. Finalize the CHANGELOG

In `CHANGELOG.md`, update the top entry:

- Change `## [vX.Y.Z] – Unreleased` to `## [vX.Y.Z] – YYYY-MM-DD` (today's date).
- Ensure the bullets accurately describe user-facing changes since the last tag.
  Cross-check with `git --no-pager log --oneline vLAST..HEAD`.
- Mark breaking changes with a leading `**Breaking:**` and security items with
  `**Security:**`, matching existing style.
- Keep prose wrapped at ~100 cols (repo Markdown style); don't reflow code/URLs.

### 4b. Bump the pinned version in docs/templates

Several files reference the previous **released** version (not `.devN`) and must
be bumped to the new `X.Y.Z`:

- `README.md` — the pinned Docker image tag examples
  (e.g. `jkreileder/cf-ips-to-hcloud-fw:X.Y.Z`, the `- \`X.Y.Z\`: ...` bullet,
  the Kubernetes `image:` line) and the attestation example `VERSION=X.Y.Z`.
- `.github/ISSUE_TEMPLATE/bug_report.md` — the example version
  `- cf-ips-to-hcloud-fw version: [e.g. X.Y.Z]`.

Find every occurrence of the old release version to be thorough (the `:latest`
and `:main` tags stay as-is — only the pinned numeric tag changes):

```bash
git --no-pager grep -nF "<old-version>" -- README.md .github/ISSUE_TEMPLATE/bug_report.md
```

`-F` matches the version literally — without it the dots in `1.2.3` are regex
wildcards and can overmatch.

If you renamed/added/removed a README section, also update the manually
maintained table of contents.

### 5. Build locally (sanity check)

```bash
make build      # rm -rf dist && uv build
ls dist         # expect a wheel + sdist for the new version
```

### 5b. Optional: spot-check image reproducibility

Only worth doing if someone is actually questioning a release, or if the
Dockerfile or `uv.lock` changed in ways that could reintroduce a timestamp (for
example, the `uv_cache.json` that `uv pip install` writes into the project's
`.dist-info`, which the Dockerfile deletes after the install). There is no CI
job for this — deliberately, since the check costs two cold builds and nothing
downstream depends on the property.

Both builds must be cache-free, or the second one just replays the first's
layers and proves nothing. Expect this to take a while: each build runs ruff, ty
and pytest inside the builder stage.

```bash
bk="$(sed -nE 's/.*image=(moby\/buildkit:[^ ]+).*/\1/p' \
  .github/workflows/docker-build.yaml | head -1)"    # same BuildKit as CI
docker buildx create --name repro-check --driver docker-container \
  --driver-opt "image=$bk" --bootstrap
for i in 1 2; do
  SOURCE_DATE_EPOCH="$(git log -1 --pretty=%ct)" docker buildx build \
    --builder repro-check --no-cache --provenance=false --sbom=false \
    --output "type=oci,dest=repro-$i.tar,rewrite-timestamp=true" .
  tar -xOf "repro-$i.tar" index.json | jq -r '.manifests[0].digest'
done
docker buildx rm repro-check
```

The two digests must be identical. If they aren't, diff the layers to find the
offending file rather than guessing — extract each tar, walk `index.json` →
manifest → `layers[]`, and compare the layer digests to find which one moved.

Two things this does **not** cover: it builds one native platform, not the
multi-arch pair, and it exports via `type=oci` rather than CI's
`type=image,push=true`, so it checks the Dockerfile's determinism rather than
the export spelling. The multi-platform *index* digest is expected to differ per
build regardless — buildx provenance records each invocation by design.

The `apk upgrade` in the final stage is the one input outside the pinned
digests: two builds match only if Alpine's package repo did not move between
them. If the digests differ, diff the two images' `apk list -I` output before
suspecting a timestamp.

### 6. Open the release PR (the bump cannot go straight to `main`)

`main` is protected, so commit on a branch and open a PR:

```bash
git switch -c release/vX.Y.Z
git add pyproject.toml uv.lock CHANGELOG.md README.md \
  .github/ISSUE_TEMPLATE/bug_report.md
git commit -s -S -m "chore(release): vX.Y.Z"
git push -u origin release/vX.Y.Z
gh pr create --base main --title "chore(release): vX.Y.Z" \
  --body "Release vX.Y.Z. Bumps version and finalizes the changelog."
```

Use the `ship-changes` skill for this if you prefer. Wait for required checks,
get the PR merged, then continue.

### 7. Tag the merged release commit

After the PR is merged, tag **the exact merge commit** — don't just tag whatever
`main` points at, since another PR could land in the meantime and advance `main`
past the release. Capture the release PR's merge SHA and tag that commit.

```bash
release_sha="$(gh pr view <release-pr-number> --json mergeCommit --jq .mergeCommit.oid)"
git fetch origin
git show "$release_sha:pyproject.toml" | grep '^version = '   # confirm X.Y.Z
git tag -s vX.Y.Z "$release_sha" -m "vX.Y.Z"
git --no-pager tag -v vX.Y.Z                                  # verify signature
```

### 8. Push the tag

The `Tag v*` ruleset restricts creating, moving and deleting `v*` tags.
Repository admins and the release App may bypass it, so an admin can push the
tag directly:

```bash
git push origin vX.Y.Z
```

The push succeeds and prints `Bypassed rule violations`. Two are expected: the
restricted creation, and a merge commit from 2023 (`f03921b`) in the history.
Tell the user about any other violation. The bypass also covers moving and
deleting tags, so GitHub won't stop either; never do them.

Pushing the tag starts the publish pipeline. Report the Actions URL:
`https://github.com/jkreileder/cf-ips-to-hcloud-fw/actions`.

> If the push is rejected, the account has no bypass — pause and tell the user;
> do not force anything or change the ruleset.

### 8b. If the publish run fails — retry per job, never re-push

Docker Hub has immutable tags enabled for `^\d+\.\d+\.\d+$`, so once `docker.yaml`
has pushed `X.Y.Z` that tag can never be overwritten **or deleted**. How you retry
matters.
This applies to automated releases too: `auto-release-publish.yaml` never retries, and its
failure message points here.
After recovering an automated release by hand, finish the steps that run never reached:
publish the draft release (step 9) and start the dev cycle (step 10).
First find out whether the image was already pushed:

```bash
run_id="$(gh run list --branch vX.Y.Z --workflow docker.yaml --limit 1 --json databaseId --jq '.[0].databaseId')"
gh run view "$run_id" --json jobs --jq '.jobs[] | "\(.name): \(.conclusion)"'
```

- **`Build` failed before/at `Build and push`** — nothing was published. Re-running
  the whole workflow is safe.
- **`Build` succeeded and `Publish to GHCR` or `Attest` failed** (a registry,
  Sigstore or GitHub blip is the common case) — use **"Re-run failed jobs"**, which
  leaves `Build` alone. Both jobs consume `needs.build.outputs.digest` and build
  nothing: the first copies that digest from Docker Hub to GHCR, the second attests
  it. If the copy failed, `Attest` was skipped and runs after it.

  ```bash
  gh run rerun "$run_id" --failed
  ```

  Ignore `gh run rerun --help`, which describes `--failed` as "including
  dependencies" — the REST endpoint it calls re-runs "all of the failed jobs and
  their **dependent** jobs", i.e. downstream, not upstream. A successful `Build`
  is not re-run, and both jobs still read its `outputs.digest` from that attempt.

- **`Build` failed *after* the push step** — that version is burned. Do not retag,
  do not delete the tag, do not re-run. Cut the next patch instead. This includes
  the `Require a digest from the push` step directly below `Build and push`: it
  can only fail once the push has happened, and it means the images are on the
  registries without attestations.

**Never re-run the whole workflow once the push has happened.** A rebuild cannot
reproduce the published digest: buildx provenance (`mode=max`) stamps a fresh
`invocationId` and start/finish timestamps into every build, which is deliberate
upstream (moby/buildkit#3421, closed not_planned) and not something
`SOURCE_DATE_EPOCH` can fix. Hub would reject the push outright; Quay and ghcr have
no immutability and would silently accept it, leaving the three registries
disagreeing about what `X.Y.Z` is.

### 9. Publish the draft release

CI creates an empty **draft** GitHub release; the dists are attached after the
PyPI publish, and provenance/SBOM attestations live in GitHub's attestation
store (verify with `gh attestation verify`, see README.md).
Once the workflows succeed, review and publish it:

```bash
gh release view vX.Y.Z
gh release edit vX.Y.Z --draft=false   # after verifying notes & assets
```

### 10. Start the next dev cycle (via a second PR)

Once the release is published, open another PR (again, not a direct push to
`main`): bump `pyproject.toml` to the next dev version — **default to the next
patch** (e.g. after releasing `1.3.0`, use `1.3.1.dev1`; escalate to a
minor/major dev version later only if the work warrants it) — and add a fresh
`## [vNEXT] – Unreleased` heading at the top of `CHANGELOG.md` with a
`- Start new development cycle` bullet.

```bash
git switch -c chore/start-vNEXT-dev-cycle
# edit pyproject.toml + CHANGELOG.md, then refresh the lock
uv lock
git commit -s -S -am "chore: start new development cycle"
git push -u origin chore/start-vNEXT-dev-cycle
gh pr create --base main --title "chore: start new development cycle" \
  --body "Begin vNEXT development."
```

Merge it (use the `ship-changes` skill if helpful).

## Completion Checklist

- [ ] `pyproject.toml` version set to the release version (no `.devN`), and
      `uv.lock` refreshed to match (`uv lock`).
- [ ] CHANGELOG top entry dated and accurate.
- [ ] Pinned version bumped in `README.md` and
      `.github/ISSUE_TEMPLATE/bug_report.md` (no stale old version remains).
- [ ] `make lint` and `make test` pass; `make build` produced dist artifacts.
- [ ] Release bump landed via a **merged PR** (not a direct push to `main`).
- [ ] Release commit is signed-off + GPG-signed.
- [ ] Annotated tag `vX.Y.Z` created on the merged commit, GPG-signed, verifies.
- [ ] Tag pushed; publish workflows green.
- [ ] Draft GitHub release reviewed and published.
- [ ] Next dev cycle started via a **second merged PR**
      (`pyproject.toml` + `CHANGELOG.md`).

## Gotchas

- `main` is protected — direct pushes are rejected. Both the release bump and
  the dev-cycle bump go through PRs; only the tag is pushed directly.
- Never publish PyPI manually — CI owns publishing on tag push.
- Docker Hub freezes exact version tags (`^\d+\.\d+\.\d+$`); they cannot be
  overwritten or deleted. A failed publish run is retried with "Re-run failed
  jobs", never by re-running the build or re-pushing the tag — see step 8b.
- Tag the **merged** release commit, so the tagged tree's `pyproject.toml`
  version (`X.Y.Z`) matches the tag (`vX.Y.Z`).
- Branch protection rejects unsigned commits/tags; ensure signing works first.
