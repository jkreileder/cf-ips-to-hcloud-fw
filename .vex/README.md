# VEX statements

The [OpenVEX](https://openvex.dev) documents here tell Docker Scout that a vulnerability it reports
does not affect a specific package version in the container image.
Both Scout scans read them: the build-time scan in `.github/workflows/docker-build.yaml` and the
daily rescan in `.github/workflows/rescan.yaml`, via `vex-location: .vex`.
Scout only accepts statements whose `author` matches the workflows' `vex-author`
(`<jk@blackdown.de>`).

Grype does not read these files; its suppressions, if any, live in `.grype.yaml`.

The statements take effect on `main` and tag builds, which scan the pushed image. A pull-request
build scans the image it loaded locally, and Scout still lists the finding there, so a new
statement is only seen to work on the first `main` build after it merges.

Each statement names exact package versions (`pkg:apk/...@<version>`), so it stops applying as
soon as the image ships a different version, and a genuinely vulnerable version is still reported.
Every statement must state its removal condition below.
Issue [#1584](https://github.com/jkreileder/cf-ips-to-hcloud-fw/issues/1584) tracks all scanner
suppressions, Scout's and Grype's; update it whenever a statement is added or removed.

| File | Vulnerability | Why it is suppressed | Remove when |
| --- | --- | --- | --- |
| `cve-2026-107891.openvex.json` | CVE-2026-107891 in `musl` / `musl-utils` 1.2.6-r5 | Alpine 3.24 fixes it in 1.2.6-r3 (secdb `v3.24/main`) and completes the incomplete upstream fix in 1.2.6-r4, but Scout applies Alpine edge's 1.2.6-r6 threshold to 3.24 packages ([docker/scout-cli#248](https://github.com/docker/scout-cli/issues/248)). 1.2.6-r3 is still affected, although secdb and so Grype treat it as fixed. | Scout fixes docker/scout-cli#248, or the image no longer ships musl 1.2.6-r5 |
| `ove-20261229-0001.openvex.json` | OVE-20261229-0001 in `musl` / `musl-utils` 1.2.6-r5 | Alpine 3.24 fixes it in 1.2.6-r5 (secdb `v3.24/main`), but Scout applies Alpine edge's 1.2.6-r9 threshold to 3.24 packages ([docker/scout-cli#248](https://github.com/docker/scout-cli/issues/248)). 1.2.6-r3 is affected and stays reported. | Scout fixes docker/scout-cli#248, or the image no longer ships musl 1.2.6-r5 |
| `cve-2026-140044.openvex.json` | CVE-2026-140044 in `busybox` / `busybox-binsh` / `ssl_client` 1.37.0-r35 | Alpine 3.24 fixes it in 1.37.0-r32 (secdb `v3.24/main`), but Scout applies Alpine edge's 1.38.0-r9 threshold to 3.24 packages ([docker/scout-cli#248](https://github.com/docker/scout-cli/issues/248)). Grype reports it correctly. | Scout fixes docker/scout-cli#248, or the image no longer ships busybox 1.37.0-r35 |
| `cve-2026-38754.openvex.json` | CVE-2026-38754 in `busybox` / `busybox-binsh` / `ssl_client` 1.37.0-r35 | Alpine 3.24 fixes it in 1.37.0-r33 (secdb `v3.24/main`), but Scout applies Alpine edge's 1.38.0-r2 threshold to 3.24 packages ([docker/scout-cli#248](https://github.com/docker/scout-cli/issues/248)). Grype reports it correctly. | Scout fixes docker/scout-cli#248, or the image no longer ships busybox 1.37.0-r35 |
| `cve-2026-38753.openvex.json` | CVE-2026-38753 in `busybox` / `busybox-binsh` / `ssl_client` 1.37.0-r35 | Alpine 3.24 fixes it in 1.37.0-r34 (secdb `v3.24/main`), but Scout applies Alpine edge's 1.38.0-r10 threshold to 3.24 packages ([docker/scout-cli#248](https://github.com/docker/scout-cli/issues/248)). Grype reports it correctly. | Scout fixes docker/scout-cli#248, or the image no longer ships busybox 1.37.0-r35 |
| `cve-2025-60876.openvex.json` | CVE-2025-60876 in `busybox` / `busybox-binsh` / `ssl_client` 1.37.0-r35 | Alpine 3.24 fixes it in 1.37.0-r35 (secdb `v3.24/main`), but Scout applies Alpine edge's 1.38.0-r11 threshold to 3.24 packages ([docker/scout-cli#248](https://github.com/docker/scout-cli/issues/248)). Grype reports it correctly. | Scout fixes docker/scout-cli#248, or the image no longer ships busybox 1.37.0-r35 |
| `cve-2026-124747.openvex.json` | CVE-2026-124747 in `busybox` / `busybox-binsh` / `ssl_client` 1.37.0-r35 | Alpine 3.24 fixes it in 1.37.0-r35 (secdb `v3.24/main`), but Scout applies Alpine edge's 1.38.0-r12 threshold to 3.24 packages ([docker/scout-cli#248](https://github.com/docker/scout-cli/issues/248)). Grype reports it correctly. | Scout fixes docker/scout-cli#248, or the image no longer ships busybox 1.37.0-r35 |
| `cve-2026-38755.openvex.json` | CVE-2026-38755 in `busybox` / `busybox-binsh` / `ssl_client` 1.37.0-r35 | Alpine 3.24 fixes it in 1.37.0-r35 (secdb `v3.24/main`), but Scout applies Alpine edge's 1.38.0-r13 threshold to 3.24 packages ([docker/scout-cli#248](https://github.com/docker/scout-cli/issues/248)). Grype reports it correctly. | Scout fixes docker/scout-cli#248, or the image no longer ships busybox 1.37.0-r35 |
| `cve-2026-119586.openvex.json` | CVE-2026-119586 in `sqlite-libs` 3.54.1-r2 and `sqlite` 3.54.1-r1 | Alpine 3.24 fixes it in 3.54.1-r1 (secdb `v3.24/main`), but Scout applies Alpine edge's 3.55.0-r0 threshold to 3.24 packages ([docker/scout-cli#248](https://github.com/docker/scout-cli/issues/248)). 3.54.1-r0 is affected and stays reported. The `sqlite` r1 entry is for the released `:1` image, whose SBOM lists the source package. | Scout fixes docker/scout-cli#248, or the image no longer ships sqlite 3.54.1-r2; drop the r1 entry once `:1` no longer ships 3.54.1-r1 |
| `cve-2026-154739.openvex.json` | CVE-2026-154739 in `sqlite-libs` 3.54.1-r2 | Alpine 3.24 fixes it in 3.54.1-r2 (secdb `v3.24/main`), but Scout applies Alpine edge's 3.55.0-r1 threshold to 3.24 packages ([docker/scout-cli#248](https://github.com/docker/scout-cli/issues/248)). 3.54.1-r1 is affected and stays reported. | Scout fixes docker/scout-cli#248, or the image no longer ships sqlite 3.54.1-r2 |
| `cve-2026-154740.openvex.json` | CVE-2026-154740 in `sqlite-libs` 3.54.1-r2 | Alpine 3.24 fixes it in 3.54.1-r2 (secdb `v3.24/main`), but Scout applies Alpine edge's 3.55.0-r1 threshold to 3.24 packages ([docker/scout-cli#248](https://github.com/docker/scout-cli/issues/248)). 3.54.1-r1 is affected and stays reported. | Scout fixes docker/scout-cli#248, or the image no longer ships sqlite 3.54.1-r2 |
