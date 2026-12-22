"""Tests for the release automation script in .github/scripts/auto_release.py.

The script is not a package, so it is loaded by path. Only the pure helpers are
covered here; the git and gh paths run in the auto-release workflows.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:  # pragma: no cover
    from types import ModuleType  # pragma: no cover

SCRIPT = Path(__file__).resolve().parents[1] / ".github" / "scripts" / "auto_release.py"


@pytest.fixture(scope="module")
def auto_release() -> ModuleType:
    """Load the script as a module.

    The container image build runs the tests from a context that holds
    ``tests/`` but not ``.github/``, so the script may be absent; skip then.
    The module is registered in ``sys.modules`` before it executes because
    ``dataclasses`` resolves the script's string annotations (it uses
    ``from __future__ import annotations``) through the module's entry there
    on Python 3.11 to 3.14.

    Returns:
        ModuleType: The executed script module.
    """
    if not SCRIPT.exists():
        pytest.skip("the release script is not part of this checkout")
    spec = importlib.util.spec_from_file_location("auto_release", SCRIPT)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_annotation_encodes_workflow_command_syntax(auto_release: ModuleType) -> None:
    """Percent, CR and LF cannot end the annotation or start another command."""
    text = "CVE-1\r\n::error::injected 100%"
    assert auto_release.annotation("warning", text) == (
        "::warning::CVE-1%0D%0A::error::injected 100%25\n"
    )


def test_fail_writes_an_encoded_error_annotation(
    auto_release: ModuleType, capsys: pytest.CaptureFixture[str]
) -> None:
    """fail() goes through the same encoding and exits 1."""
    with pytest.raises(SystemExit) as e:
        auto_release.fail("first\nsecond")
    assert e.value.code == 1
    assert capsys.readouterr().err == "::error::first%0Asecond\n"


@pytest.mark.parametrize("version", ["1.2.3", "0.0.0", "10.20.30"])
def test_parse_final_accepts_final_versions(
    auto_release: ModuleType, version: str
) -> None:
    """Plain X.Y.Z parses into integers."""
    assert auto_release.parse_final(version) == tuple(
        int(part) for part in version.split(".")
    )


@pytest.mark.parametrize(
    "version",
    ["1.2.3\n", "1.2.3.dev1", "v1.2.3", "01.2.3", "1.2", "1.2.3 ", "1.2.3rc1"],
)
def test_parse_final_rejects_anything_else(
    auto_release: ModuleType, version: str, capsys: pytest.CaptureFixture[str]
) -> None:
    """A trailing newline, a dev suffix, a prefix or a leading zero is not final."""
    with pytest.raises(SystemExit):
        auto_release.parse_final(version)
    assert "not a final X.Y.Z version" in capsys.readouterr().err


def test_dev_version_regex_matches_exactly(auto_release: ModuleType) -> None:
    """The dev regex pairs with fullmatch and refuses a trailing newline."""
    assert auto_release.DEV_VERSION_RE.fullmatch("1.2.3.dev1")
    assert auto_release.DEV_VERSION_RE.fullmatch("1.2.3.dev1\n") is None
    assert auto_release.DEV_VERSION_RE.fullmatch("1.02.3.dev1") is None


def test_write_outputs_rejects_line_breaks(
    auto_release: ModuleType,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A value with a line break would become a second output; it is refused."""
    output = tmp_path / "output"
    monkeypatch.setenv("GITHUB_OUTPUT", str(output))
    with pytest.raises(SystemExit):
        auto_release.write_outputs(release="false\nrelease=true")
    assert "would span more than one line" in capsys.readouterr().err
    assert not output.exists()


def test_write_outputs_appends_one_line_per_output(
    auto_release: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Well-formed outputs are appended to GITHUB_OUTPUT and echoed."""
    output = tmp_path / "output"
    monkeypatch.setenv("GITHUB_OUTPUT", str(output))
    auto_release.write_outputs(release="true", version="1.2.3")
    assert output.read_text() == "release=true\nversion=1.2.3\n"


def stages(
    builder: str, final: str, uv: str = "0.13.13"
) -> dict[str, tuple[str, str, str]]:
    """Build the stage map of a Dockerfile shaped like the repository's.

    Returns:
        dict[str, tuple[str, str, str]]: Stage name to (image, tag, digest).
    """
    return {
        "uv-tools-trixie": ("astral/uv", f"{uv}-python3.15-trixie", f"sha256:{uv}t"),
        "uv-tools-alpine": (
            "astral/uv",
            f"{uv}-python3.15-alpine3.23",
            f"sha256:{uv}a",
        ),
        "builder": ("python", f"{builder}-trixie", f"sha256:{builder}t"),
        "final-image": ("python", f"{final}-alpine3.24", f"sha256:{final}a"),
    }


def test_base_image_changes_names_an_image_once_when_all_stages_move(
    auto_release: ModuleType,
) -> None:
    """A version change every stage of an image made needs no stage names."""
    assert auto_release.base_image_changes(
        stages("3.15.2", "3.15.2", uv="0.13.10"), stages("3.15.3", "3.15.3")
    ) == (
        "- Refreshed the pinned base images (`astral/uv` 0.13.10 → 0.13.13, "
        "`python` 3.15.2 → 3.15.3)"
    )


def test_base_image_changes_names_the_stages_that_moved_alone(
    auto_release: ModuleType,
) -> None:
    """A build stage that moves ahead of the final image is named as such."""
    assert auto_release.base_image_changes(
        stages("3.15.2", "3.15.2"), stages("3.15.3", "3.15.2")
    ) == (
        "- Refreshed the pinned base images (`python` 3.15.2 → 3.15.3 in the "
        "`builder` stage)"
    )


def test_base_image_changes_names_stages_that_move_differently(
    auto_release: ModuleType,
) -> None:
    """Stages of one image that make different changes are told apart."""
    assert auto_release.base_image_changes(
        stages("3.15.2", "3.15.1"), stages("3.15.3", "3.15.2")
    ) == (
        "- Refreshed the pinned base images (`python` 3.15.2 → 3.15.3 in the "
        "`builder` stage and 3.15.1 →\n  3.15.2 in the `final-image` stage)"
    )


def test_base_image_changes_reports_new_digests(auto_release: ModuleType) -> None:
    """A tag that kept its version but changed its digest reads as new digests."""
    new = stages("3.15.3", "3.15.3")
    new["final-image"] = (*new["final-image"][:2], "sha256:rebuilt")
    assert auto_release.base_image_changes(stages("3.15.3", "3.15.3"), new) == (
        "- Refreshed the pinned base images (new `python:3.15.3` digests)"
    )


def test_base_image_changes_is_none_without_changes(auto_release: ModuleType) -> None:
    """Identical Dockerfiles produce no bullet."""
    same = stages("3.15.3", "3.15.3")
    assert auto_release.base_image_changes(same, dict(same)) is None


def grype_report(
    path: Path, revision: str, findings: dict[tuple[str, str], str]
) -> Path:
    """Write a minimal Grype JSON report.

    Returns:
        Path: The report file.
    """
    labels = {
        "org.opencontainers.image.revision": revision,
        "org.opencontainers.image.version": "1.2.3",
    }
    matches = [
        {
            "vulnerability": {
                "id": vulnerability,
                "severity": "High",
                "fix": {"versions": ["9"]},
            },
            "artifact": {"name": package, "version": version},
        }
        for (vulnerability, package), version in findings.items()
    ]
    report = {"source": {"target": {"labels": labels}}, "matches": matches}
    path.write_text(json.dumps(report), encoding="utf-8")
    return path


def test_load_reports_keeps_a_finding_of_any_platform(
    auto_release: ModuleType, tmp_path: Path
) -> None:
    """A finding on one platform counts, and shared ones merge their versions."""
    amd64 = grype_report(tmp_path / "amd64.json", "abc", {("CVE-1", "a"): "1"})
    arm64 = grype_report(
        tmp_path / "arm64.json", "abc", {("CVE-1", "a"): "2", ("CVE-2", "b"): "3"}
    )
    report = auto_release.load_reports([amd64, arm64])
    installed = {key: finding.installed for key, finding in report.findings.items()}
    assert installed == {("CVE-1", "a"): "1, 2", ("CVE-2", "b"): "3"}
    assert report.label("org.opencontainers.image.version") == "1.2.3"


def test_load_reports_rejects_reports_of_different_builds(
    auto_release: ModuleType, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A tag that moved between the platform scans must not go unnoticed."""
    amd64 = grype_report(tmp_path / "amd64.json", "abc", {})
    arm64 = grype_report(tmp_path / "arm64.json", "def", {})
    with pytest.raises(SystemExit):
        auto_release.load_reports([amd64, arm64])
    assert "different builds" in capsys.readouterr().err
