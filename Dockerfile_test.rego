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
