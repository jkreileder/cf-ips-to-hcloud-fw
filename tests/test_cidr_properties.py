"""Property-based tests for Cloudflare CIDR validation and canonicalization.

The rejection property uses an oracle independent of the validator's own block
lists: Python's per-address ``is_global``, which follows the IANA
special-purpose registries, plus multicast. ``st.ip_addresses()`` draws from
those registries' blocks about half the time, so networks around them come up
constantly rather than by luck. A block missing from Hypothesis's copy of the
registries (3fff::/20, for one) is never drawn; the example tests in
test_models.py pin those.
"""

from __future__ import annotations

import ipaddress
from ipaddress import IPv4Address, IPv4Network, IPv6Address, IPv6Network
from typing import Literal
from unittest.mock import patch

import pytest
from cloudflare.types.ips.ip_list_response import PublicIPIPs
from hypothesis import given, settings
from hypothesis import strategies as st
from pydantic import ValidationError
from test_models import _REJECTED, PUBLISHED_IPV4_CIDRS, PUBLISHED_IPV6_CIDRS

from cf_ips_to_hcloud_fw.cloudflare import get_cloudflare_cidrs
from cf_ips_to_hcloud_fw.models import CloudflareIPNetworks

# Valid companions for the IP version not under test.
_OTHER_IPV4 = ["173.245.48.0/20"]
_OTHER_IPV6 = ["2400:cb00::/32"]

_FLOOR = {4: 8, 6: 16}
_BITS = {4: 32, 6: 128}


def _validate(network: IPv4Network | IPv6Network) -> None:
    """Run one network through the model, paired with a valid other version.

    Args:
        network: The network to validate.
    """
    if isinstance(network, IPv4Network):
        CloudflareIPNetworks(ipv4_cidrs=[str(network)], ipv6_cidrs=_OTHER_IPV6)
    else:
        CloudflareIPNetworks(ipv4_cidrs=_OTHER_IPV4, ipv6_cidrs=[str(network)])


@pytest.mark.parametrize("network", [_OTHER_IPV4[0], _OTHER_IPV6[0]])
def test_validate_accepts_the_companion_ranges(network: str) -> None:
    """The companions pass, so a rejection in _validate is the tested network's."""
    _validate(ipaddress.ip_network(network))


def _unreachable(addr: IPv4Address | IPv6Address) -> bool:
    """Whether an address must never be inside a Cloudflare allow rule.

    Args:
        addr: The address to classify.

    Returns:
        bool: True when the address is not global unicast.
    """
    return not addr.is_global or addr.is_multicast


@st.composite
def networks_around(
    draw: st.DrawFn, version: Literal[4, 6]
) -> tuple[IPv4Address | IPv6Address, IPv4Network | IPv6Network]:
    """Generate an address and a network at or above the floor containing it.

    Args:
        draw: Hypothesis draw function.
        version: 4 or 6.

    Returns:
        tuple: The anchor address and the network containing it.
    """
    addr = draw(st.ip_addresses(v=version))
    prefix = draw(st.integers(_FLOOR[version], _BITS[version]))
    return addr, ipaddress.ip_network(f"{addr}/{prefix}", strict=False)


# A /24 is a small target among the registries' blocks: at the default 100
# examples a /24 dropped from the validator can go undetected, while 2000
# finds each one in about a second per IP version.
@settings(max_examples=2000, deadline=None)
@pytest.mark.parametrize("version", [4, 6])
@given(data=st.data())
def test_networks_around_unreachable_addresses_are_rejected(
    version: Literal[4, 6], data: st.DataObject
) -> None:
    """A network containing non-global or multicast space is never accepted."""
    addr, network = data.draw(networks_around(version))
    try:
        _validate(network)
    except ValidationError as e:
        # Only a routability refusal of the network under test counts; any
        # other failure would make every example look correctly rejected.
        errors = e.errors()
        assert errors
        assert all(err["loc"][0] == f"ipv{version}_cidrs" for err in errors)
        assert all(_REJECTED in err["msg"] for err in errors)
        return
    # Accepted: the anchor and any other address inside must be global unicast.
    assert not _unreachable(addr), f"{network} accepted around {addr}"
    inside = data.draw(st.ip_addresses(network=network))
    assert not _unreachable(inside), f"{network} accepted around {inside}"


@st.composite
def published_subnets(
    draw: st.DrawFn, published: list[str]
) -> IPv4Network | IPv6Network:
    """Generate a subnet of one of Cloudflare's published ranges.

    Args:
        draw: Hypothesis draw function.
        published: The published ranges of one IP version.

    Returns:
        IPv4Network | IPv6Network: A network inside a published range.
    """
    parent = ipaddress.ip_network(draw(st.sampled_from(published)))
    prefix = draw(st.integers(parent.prefixlen, parent.max_prefixlen))
    addr = draw(st.ip_addresses(network=parent))
    return ipaddress.ip_network(f"{addr}/{prefix}", strict=False)


@settings(deadline=None)
@given(
    v4=st.lists(published_subnets(PUBLISHED_IPV4_CIDRS), min_size=1, max_size=5),
    v6=st.lists(published_subnets(PUBLISHED_IPV6_CIDRS), min_size=1, max_size=5),
)
def test_subnets_of_published_ranges_are_accepted(
    v4: list[IPv4Network], v6: list[IPv6Network]
) -> None:
    """No false rejections: one would abort the whole sync."""
    CloudflareIPNetworks(
        ipv4_cidrs=[str(n) for n in v4], ipv6_cidrs=[str(n) for n in v6]
    )


def _spellings(network: IPv4Network | IPv6Network) -> st.SearchStrategy[str]:
    """Generate spellings of a network that Python parses back to it.

    Args:
        network: The network to spell.

    Returns:
        st.SearchStrategy[str]: Canonical and non-canonical spellings.
    """
    addr, prefix = network.network_address, network.prefixlen
    forms = [str(network), f"{addr}/0{prefix}"]
    if prefix == network.max_prefixlen:
        forms.append(str(addr))
    if isinstance(network, IPv4Network):
        forms.append(f"{addr}/{network.netmask}")
        # A /32's hostmask, 0.0.0.0, reads back as a /0 netmask.
        if prefix < network.max_prefixlen:
            forms.append(f"{addr}/{network.hostmask}")
    else:
        forms += [str(network).upper(), f"{addr.exploded}/{prefix}"]
    return st.sampled_from(forms)


@st.composite
def spelled(draw: st.DrawFn, published: list[str]) -> tuple[str, ...]:
    """Generate a list of spellings of published subnets, with repeats.

    Args:
        draw: Hypothesis draw function.
        published: The published ranges of one IP version.

    Returns:
        tuple[str, ...]: Spellings, some naming the same network twice.
    """
    networks = draw(st.lists(published_subnets(published), min_size=1, max_size=4))
    picks = draw(st.lists(st.sampled_from(networks), min_size=1, max_size=6))
    return tuple(draw(_spellings(n)) for n in picks)


@settings(deadline=None)
@given(v4=spelled(PUBLISHED_IPV4_CIDRS), v6=spelled(PUBLISHED_IPV6_CIDRS))
def test_get_cloudflare_cidrs_output_is_canonical(
    v4: tuple[str, ...], v6: tuple[str, ...]
) -> None:
    """Output names exactly the input networks, canonical, deduplicated, sorted."""
    response = PublicIPIPs(ipv4_cidrs=list(v4), ipv6_cidrs=list(v6))
    with patch("cf_ips_to_hcloud_fw.cloudflare.cf_ips_list", return_value=response):
        result = get_cloudflare_cidrs()

    for given_cidrs, out in ((v4, result.ipv4_cidrs), (v6, result.ipv6_cidrs)):
        assert out == sorted(set(out))
        assert all(str(ipaddress.ip_network(c)) == c for c in out)
        assert {ipaddress.ip_network(c) for c in out} == {
            ipaddress.ip_network(c) for c in given_cidrs
        }
