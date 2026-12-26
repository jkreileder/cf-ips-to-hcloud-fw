# Build policy for Dockerfile, loaded automatically by buildx (>= 0.31) for
# every build of it, local and CI alike. Deny by default: the build context is
# allowed, and images only from the repositories below and only when pinned by
# digest; some must also be signed. Nothing else (ADD of URLs or git
# repositories) is allowed.
#
# Dockerfile_test.rego tests it; run `docker buildx policy test .`.
package docker

default allow := false

# Base images, which carry no signature that a policy can read. astral/uv keeps
# its signed provenance in GitHub's attestation store, not in the registry; the
# docker-build workflow verifies it with `gh attestation verify` instead.
# library/python has none.
unsigned_repos := {
	"docker.io/astral/uv",
	"docker.io/library/python",
}

# Repositories whose images must be signed by Docker's builder, with the source
# repository each must be built from: the `# syntax=` frontend, the SBOM scanner
# that the docker-build workflow passes to buildx as `--sbom generator=` on push
# builds, and the BuildKit and binfmt images, which it checks before starting
# them.
#
# `tag_prefix` is what the source repository's release tags have in front of the
# image's tag. binfmt releases are built from a branch, so for them `ref` names
# that branch, and the signature does not show which release an image is.
signed_repos := {
	"docker.io/docker/buildkit-syft-scanner": {"source": "https://github.com/docker/buildkit-syft-scanner", "tag_prefix": "v"},
	"docker.io/docker/dockerfile": {"source": "https://github.com/moby/buildkit", "tag_prefix": "dockerfile/"},
	"docker.io/moby/buildkit": {"source": "https://github.com/moby/buildkit", "tag_prefix": ""},
	"docker.io/tonistiigi/binfmt": {"source": "https://github.com/tonistiigi/binfmt", "ref": "refs/heads/master"},
}

expected_ref := signed_repos[input.image.fullRepo].ref

expected_ref := sprintf("refs/tags/%s%s", [signed_repos[input.image.fullRepo].tag_prefix, input.image.tag])

allowed_repo if input.image.fullRepo in unsigned_repos

allowed_repo if signed_repos[input.image.fullRepo]

# buildx lists only signatures it has verified against Sigstore. The builder
# signs branch builds and every release alike, so the ref has to match too.
signed if {
	some signature in input.image.signatures
	signature.kind == "docker-github-builder"
	signature.signer.issuer == "https://token.actions.githubusercontent.com"
	startswith(signature.signer.buildSignerURI, "https://github.com/docker/github-builder/.github/workflows/")
	signature.signer.runnerEnvironment == "github-hosted"
	signature.signer.sourceRepositoryURI == signed_repos[input.image.fullRepo].source
	signature.signer.sourceRepositoryRef == expected_ref
}

allow if input.local

allow if {
	input.image.fullRepo in unsigned_repos
	input.image.isCanonical
}

allow if {
	input.image.isCanonical
	signed
}

deny_msg contains msg if {
	not allow
	input.image
	not allowed_repo
	msg := sprintf("image %s is not in the allowed repositories", [input.image.ref])
}

deny_msg contains msg if {
	not allow
	input.image
	not input.image.isCanonical
	msg := sprintf("image %s is not pinned by digest", [input.image.ref])
}

deny_msg contains msg if {
	not allow
	input.image.isCanonical
	expected := signed_repos[input.image.fullRepo]
	msg := sprintf("image %s is not signed by Docker's builder for the expected ref of %s", [input.image.ref, expected.source])
}

deny_msg contains msg if {
	not allow
	not input.image
	not input.local
	msg := "only the build context and allowlisted images are allowed (no ADD of URLs or git repositories)"
}

decision :={"allow": allow, "deny_msg": deny_msg}
