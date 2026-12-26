# Tests for Dockerfile.rego; run with `docker buildx policy test .`.
#
# A normal build only shows that the policy accepts the images in use. These
# show that it still rejects everything else. buildx reads each `with input as`
# value as JSON, so it must be a literal, not a reference to a shared rule. Only
# PASS or FAIL counts: the `allow=` shown next to it can differ from what the
# test evaluated.
package docker

test_allows_build_context if {
	decision.allow with input as {"local": {"name": "context"}}
}

test_allows_pinned_image_from_allowed_repo if {
	decision.allow with input as {"image": {"ref": "docker.io/library/python:3", "fullRepo": "docker.io/library/python", "isCanonical": true}}
}

test_denies_unpinned_image if {
	result := decision with input as {"image": {"ref": "docker.io/library/python:3", "fullRepo": "docker.io/library/python", "isCanonical": false}}
	not result.allow
	result.deny_msg == {"image docker.io/library/python:3 is not pinned by digest"}
}

test_denies_image_from_other_repo if {
	result := decision with input as {"image": {"ref": "docker.io/library/alpine:3", "fullRepo": "docker.io/library/alpine", "isCanonical": true}}
	not result.allow
	result.deny_msg == {"image docker.io/library/alpine:3 is not in the allowed repositories"}
}

test_denies_url if {
	result := decision with input as {"http": {"url": "https://example.com/file"}}
	not result.allow
	count(result.deny_msg) == 1
}

test_denies_git_repository if {
	result := decision with input as {"git": {"remote": "https://github.com/example/repo.git"}}
	not result.allow
	count(result.deny_msg) == 1
}

# The denied signatures below differ from an allowed one in a single field each.

test_allows_signed_frontend if {
	decision.allow with input as {"image": {"ref": "docker.io/docker/dockerfile:1", "fullRepo": "docker.io/docker/dockerfile", "tag": "1", "isCanonical": true, "signatures": [{"kind": "docker-github-builder", "signer": {"issuer": "https://token.actions.githubusercontent.com", "buildSignerURI": "https://github.com/docker/github-builder/.github/workflows/bake.yml@0123", "runnerEnvironment": "github-hosted", "sourceRepositoryRef": "refs/tags/dockerfile/1", "sourceRepositoryURI": "https://github.com/moby/buildkit"}}]}}
}

test_allows_signed_buildkit if {
	decision.allow with input as {"image": {"ref": "docker.io/moby/buildkit:v1", "fullRepo": "docker.io/moby/buildkit", "tag": "v1", "isCanonical": true, "signatures": [{"kind": "docker-github-builder", "signer": {"issuer": "https://token.actions.githubusercontent.com", "buildSignerURI": "https://github.com/docker/github-builder/.github/workflows/bake.yml@0123", "runnerEnvironment": "github-hosted", "sourceRepositoryRef": "refs/tags/v1", "sourceRepositoryURI": "https://github.com/moby/buildkit"}}]}}
}

test_allows_signed_sbom_generator if {
	decision.allow with input as {"image": {"ref": "docker.io/docker/buildkit-syft-scanner:1", "fullRepo": "docker.io/docker/buildkit-syft-scanner", "tag": "1", "isCanonical": true, "signatures": [{"kind": "docker-github-builder", "signer": {"issuer": "https://token.actions.githubusercontent.com", "buildSignerURI": "https://github.com/docker/github-builder/.github/workflows/bake.yml@0123", "runnerEnvironment": "github-hosted", "sourceRepositoryRef": "refs/tags/v1", "sourceRepositoryURI": "https://github.com/docker/buildkit-syft-scanner"}}]}}
}

test_allows_signed_binfmt if {
	decision.allow with input as {"image": {"ref": "docker.io/tonistiigi/binfmt:qemu-v1", "fullRepo": "docker.io/tonistiigi/binfmt", "tag": "qemu-v1", "isCanonical": true, "signatures": [{"kind": "docker-github-builder", "signer": {"issuer": "https://token.actions.githubusercontent.com", "buildSignerURI": "https://github.com/docker/github-builder/.github/workflows/bake.yml@0123", "runnerEnvironment": "github-hosted", "sourceRepositoryRef": "refs/heads/master", "sourceRepositoryURI": "https://github.com/tonistiigi/binfmt"}}]}}
}

test_denies_unsigned_image if {
	result := decision with input as {"image": {"ref": "docker.io/docker/dockerfile:1", "fullRepo": "docker.io/docker/dockerfile", "tag": "1", "isCanonical": true}}
	not result.allow
	result.deny_msg == {"image docker.io/docker/dockerfile:1 is not signed by Docker's builder for the expected ref of https://github.com/moby/buildkit"}
}

test_denies_signature_for_other_source if {
	result := decision with input as {"image": {"ref": "docker.io/docker/dockerfile:1", "fullRepo": "docker.io/docker/dockerfile", "tag": "1", "isCanonical": true, "signatures": [{"kind": "docker-github-builder", "signer": {"issuer": "https://token.actions.githubusercontent.com", "buildSignerURI": "https://github.com/docker/github-builder/.github/workflows/bake.yml@0123", "runnerEnvironment": "github-hosted", "sourceRepositoryRef": "refs/tags/dockerfile/1", "sourceRepositoryURI": "https://github.com/tonistiigi/binfmt"}}]}}
	not result.allow
	result.deny_msg == {"image docker.io/docker/dockerfile:1 is not signed by Docker's builder for the expected ref of https://github.com/moby/buildkit"}
}

test_denies_signature_for_branch_build if {
	result := decision with input as {"image": {"ref": "docker.io/docker/dockerfile:1", "fullRepo": "docker.io/docker/dockerfile", "tag": "1", "isCanonical": true, "signatures": [{"kind": "docker-github-builder", "signer": {"issuer": "https://token.actions.githubusercontent.com", "buildSignerURI": "https://github.com/docker/github-builder/.github/workflows/bake.yml@0123", "runnerEnvironment": "github-hosted", "sourceRepositoryRef": "refs/heads/master", "sourceRepositoryURI": "https://github.com/moby/buildkit"}}]}}
	not result.allow
	result.deny_msg == {"image docker.io/docker/dockerfile:1 is not signed by Docker's builder for the expected ref of https://github.com/moby/buildkit"}
}

test_denies_signature_for_other_release if {
	result := decision with input as {"image": {"ref": "docker.io/docker/dockerfile:1", "fullRepo": "docker.io/docker/dockerfile", "tag": "1", "isCanonical": true, "signatures": [{"kind": "docker-github-builder", "signer": {"issuer": "https://token.actions.githubusercontent.com", "buildSignerURI": "https://github.com/docker/github-builder/.github/workflows/bake.yml@0123", "runnerEnvironment": "github-hosted", "sourceRepositoryRef": "refs/tags/dockerfile/2", "sourceRepositoryURI": "https://github.com/moby/buildkit"}}]}}
	not result.allow
	result.deny_msg == {"image docker.io/docker/dockerfile:1 is not signed by Docker's builder for the expected ref of https://github.com/moby/buildkit"}
}

test_denies_signature_of_other_kind if {
	result := decision with input as {"image": {"ref": "docker.io/docker/dockerfile:1", "fullRepo": "docker.io/docker/dockerfile", "tag": "1", "isCanonical": true, "signatures": [{"kind": "self-signed", "signer": {"issuer": "https://token.actions.githubusercontent.com", "buildSignerURI": "https://github.com/docker/github-builder/.github/workflows/bake.yml@0123", "runnerEnvironment": "github-hosted", "sourceRepositoryRef": "refs/tags/dockerfile/1", "sourceRepositoryURI": "https://github.com/moby/buildkit"}}]}}
	not result.allow
	result.deny_msg == {"image docker.io/docker/dockerfile:1 is not signed by Docker's builder for the expected ref of https://github.com/moby/buildkit"}
}

test_denies_signature_from_other_issuer if {
	result := decision with input as {"image": {"ref": "docker.io/docker/dockerfile:1", "fullRepo": "docker.io/docker/dockerfile", "tag": "1", "isCanonical": true, "signatures": [{"kind": "docker-github-builder", "signer": {"issuer": "https://accounts.google.com", "buildSignerURI": "https://github.com/docker/github-builder/.github/workflows/bake.yml@0123", "runnerEnvironment": "github-hosted", "sourceRepositoryRef": "refs/tags/dockerfile/1", "sourceRepositoryURI": "https://github.com/moby/buildkit"}}]}}
	not result.allow
	result.deny_msg == {"image docker.io/docker/dockerfile:1 is not signed by Docker's builder for the expected ref of https://github.com/moby/buildkit"}
}

test_denies_signature_from_other_builder if {
	result := decision with input as {"image": {"ref": "docker.io/docker/dockerfile:1", "fullRepo": "docker.io/docker/dockerfile", "tag": "1", "isCanonical": true, "signatures": [{"kind": "docker-github-builder", "signer": {"issuer": "https://token.actions.githubusercontent.com", "buildSignerURI": "https://github.com/moby/buildkit/.github/workflows/buildkit.yml@0123", "runnerEnvironment": "github-hosted", "sourceRepositoryRef": "refs/tags/dockerfile/1", "sourceRepositoryURI": "https://github.com/moby/buildkit"}}]}}
	not result.allow
	result.deny_msg == {"image docker.io/docker/dockerfile:1 is not signed by Docker's builder for the expected ref of https://github.com/moby/buildkit"}
}

test_denies_signature_from_self_hosted_runner if {
	result := decision with input as {"image": {"ref": "docker.io/docker/dockerfile:1", "fullRepo": "docker.io/docker/dockerfile", "tag": "1", "isCanonical": true, "signatures": [{"kind": "docker-github-builder", "signer": {"issuer": "https://token.actions.githubusercontent.com", "buildSignerURI": "https://github.com/docker/github-builder/.github/workflows/bake.yml@0123", "runnerEnvironment": "self-hosted", "sourceRepositoryRef": "refs/tags/dockerfile/1", "sourceRepositoryURI": "https://github.com/moby/buildkit"}}]}}
	not result.allow
	result.deny_msg == {"image docker.io/docker/dockerfile:1 is not signed by Docker's builder for the expected ref of https://github.com/moby/buildkit"}
}

test_denies_binfmt_from_other_branch if {
	result := decision with input as {"image": {"ref": "docker.io/tonistiigi/binfmt:qemu-v1", "fullRepo": "docker.io/tonistiigi/binfmt", "tag": "qemu-v1", "isCanonical": true, "signatures": [{"kind": "docker-github-builder", "signer": {"issuer": "https://token.actions.githubusercontent.com", "buildSignerURI": "https://github.com/docker/github-builder/.github/workflows/bake.yml@0123", "runnerEnvironment": "github-hosted", "sourceRepositoryRef": "refs/heads/test", "sourceRepositoryURI": "https://github.com/tonistiigi/binfmt"}}]}}
	not result.allow
	result.deny_msg == {"image docker.io/tonistiigi/binfmt:qemu-v1 is not signed by Docker's builder for the expected ref of https://github.com/tonistiigi/binfmt"}
}

test_denies_signed_image_without_digest if {
	result := decision with input as {"image": {"ref": "docker.io/docker/dockerfile:1", "fullRepo": "docker.io/docker/dockerfile", "tag": "1", "isCanonical": false, "signatures": [{"kind": "docker-github-builder", "signer": {"issuer": "https://token.actions.githubusercontent.com", "buildSignerURI": "https://github.com/docker/github-builder/.github/workflows/bake.yml@0123", "runnerEnvironment": "github-hosted", "sourceRepositoryRef": "refs/tags/dockerfile/1", "sourceRepositoryURI": "https://github.com/moby/buildkit"}}]}}
	not result.allow
	result.deny_msg == {"image docker.io/docker/dockerfile:1 is not pinned by digest"}
}
