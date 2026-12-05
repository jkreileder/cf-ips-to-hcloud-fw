"""Property-based tests for the Hetzner firewall rule update logic.

``set_rules`` replaces a firewall's whole rule set, so the guarantees that
matter hold over every rule mix, not just hand-picked examples: unmarked and
outbound rules are never touched or dropped, marked inbound rules hold exactly
the Cloudflare ranges, and a write happens only when something changed.
"""

from __future__ import annotations

import copy
import ipaddress
from typing import NamedTuple
from unittest.mock import MagicMock

from hcloud import APIException
from hcloud.firewalls.domain import Firewall, FirewallRule
from hypothesis import given, settings
from hypothesis import strategies as st

from cf_ips_to_hcloud_fw.firewall import CF_ALL, CF_IPV4, CF_IPV6, update_firewall
from cf_ips_to_hcloud_fw.models import CloudflareCIDRs

# Marker -> (targets IPv4, targets IPv6).
MARKERS = {CF_IPV4: (True, False), CF_IPV6: (False, True), CF_ALL: (True, True)}

# Description text that cannot spell a marker by accident, so a rule's expected
# targets come from how it was generated rather than from repeating the
# substring checks under test. Parts are joined with spaces for the same
# reason: markers written back to back can spell a third one.
FILLER = st.text(st.characters(exclude_characters="_"), max_size=10)

# Spellings close to a marker that must not match one.
NEAR_MISSES = ("__cloudflare_ips__", "CLOUDFLARE_IPS_V4", "__CLOUDFLARE_IPS_V5__")


class RuleSnapshot(NamedTuple):
    """Every field of a rule, copied so later mutation can't change it."""

    direction: str
    protocol: str
    port: str | None
    description: str | None
    destination_ips: list[str] | None
    source_ips: list[str] | None


class Scenario(NamedTuple):
    """A firewall's rules, the CIDRs to sync, and each rule's expected sources.

    ``expected[i]`` is None when rule ``i`` must be left exactly as it was.
    """

    cf: CloudflareCIDRs
    rules: list[FirewallRule]
    expected: list[set[str] | None]


def snapshot(rule: FirewallRule) -> RuleSnapshot:
    """Copy every field of a rule.

    Args:
        rule: The rule to copy.

    Returns:
        RuleSnapshot: An independent copy of the rule's fields.
    """
    return RuleSnapshot(
        direction=rule.direction,
        protocol=rule.protocol,
        port=rule.port,
        description=rule.description,
        destination_ips=copy.deepcopy(rule.destination_ips),
        source_ips=copy.deepcopy(rule.source_ips),
    )


def network(addr: ipaddress.IPv4Address | ipaddress.IPv6Address, prefix: int) -> str:
    """Return the canonical text of the network containing an address.

    Args:
        addr: Any address in the network.
        prefix: Prefix length of the network.

    Returns:
        str: The network in ``str(ip_network(...))`` form.
    """
    return str(ipaddress.ip_network(f"{addr}/{prefix}", strict=False))


IPV4_CIDRS = st.builds(network, st.ip_addresses(v=4), st.integers(8, 32))
IPV6_CIDRS = st.builds(network, st.ip_addresses(v=6), st.integers(8, 128))

# The shape get_cloudflare_cidrs() returns: canonical, deduplicated, sorted and
# non-empty per IP version.
CF_CIDRS = st.builds(
    lambda v4, v6: CloudflareCIDRs(ipv4_cidrs=sorted(v4), ipv6_cidrs=sorted(v6)),
    st.sets(IPV4_CIDRS, min_size=1, max_size=5),
    st.sets(IPV6_CIDRS, min_size=1, max_size=5),
)


@st.composite
def rule_and_expectation(
    draw: st.DrawFn, cf: CloudflareCIDRs
) -> tuple[FirewallRule, set[str] | None]:
    """Generate a rule and the source set it must end up with.

    Args:
        draw: Hypothesis draw function.
        cf: The CIDRs the firewall is synced to.

    Returns:
        tuple[FirewallRule, set[str] | None]: The rule, and its expected
        source set, or None when the rule must not change.
    """
    direction = draw(
        st.sampled_from([FirewallRule.DIRECTION_IN, FirewallRule.DIRECTION_OUT])
    )
    markers = draw(st.sets(st.sampled_from(sorted(MARKERS)), max_size=2))
    noise = draw(st.lists(st.sampled_from(NEAR_MISSES), max_size=2))
    parts = draw(st.permutations([draw(FILLER), *markers, *noise, draw(FILLER)]))
    description = " ".join(parts).strip() or None

    ipv4 = any(MARKERS[m][0] for m in markers)
    ipv6 = any(MARKERS[m][1] for m in markers)
    wanted = set(cf.ipv4_cidrs if ipv4 else []) | set(cf.ipv6_cidrs if ipv6 else [])
    expected = wanted if direction == FirewallRule.DIRECTION_IN and wanted else None

    # Hetzner rules carry source IPs when inbound and destination IPs when
    # outbound, never both. An inbound rule's current sources are already
    # correct in any order, unset, or arbitrary.
    any_cidrs = st.lists(st.one_of(IPV4_CIDRS, IPV6_CIDRS), max_size=4)
    if direction == FirewallRule.DIRECTION_IN:
        current_options = [st.none(), any_cidrs]
        if wanted:
            current_options.append(st.permutations(sorted(wanted)))
        source_ips, destination_ips = draw(st.one_of(current_options)), []
    else:
        source_ips, destination_ips = [], draw(any_cidrs)
    rule = FirewallRule(
        direction=direction,
        protocol=draw(
            st.sampled_from([FirewallRule.PROTOCOL_TCP, FirewallRule.PROTOCOL_UDP])
        ),
        source_ips=source_ips,
        port=draw(st.sampled_from([None, "443", "80-8080"])),
        destination_ips=destination_ips,
        description=description,
    )
    return rule, expected


@st.composite
def scenarios(draw: st.DrawFn) -> Scenario:
    """Generate a firewall's rules together with the expected outcome.

    Args:
        draw: Hypothesis draw function.

    Returns:
        Scenario: CIDRs, rules, and per-rule expectations.
    """
    cf = draw(CF_CIDRS)
    pairs = draw(st.lists(rule_and_expectation(cf), min_size=1, max_size=8))
    return Scenario(
        cf=cf,
        rules=[rule for rule, _ in pairs],
        expected=[expected for _, expected in pairs],
    )


# No per-example deadline: runtimes on shared CI runners under branch
# coverage vary too much for one, and a timeout here says nothing about
# firewall.py.
@settings(deadline=None)
@given(scenarios())
def test_update_firewall_properties(scenario: Scenario) -> None:
    """update_firewall changes only marked inbound rules, and only when needed."""
    before = [snapshot(rule) for rule in scenario.rules]
    fw = Firewall(name="fw", rules=scenario.rules)
    client = MagicMock()

    assert update_firewall(client, fw, scenario.cf, project_index=1) is True

    # The rule list keeps its identity, length and order: nothing is dropped
    # from, added to, or reordered in what set_rules will replace.
    assert fw.rules is scenario.rules
    assert len(fw.rules) == len(before)
    for rule, old, expected in zip(fw.rules, before, scenario.expected, strict=True):
        if expected is None:
            # Unmarked and outbound rules are untouched, every field.
            assert snapshot(rule) == old
        else:
            # Marked inbound rules hold exactly the Cloudflare ranges, and
            # nothing else about them changes. A rewritten list must hold each
            # range once; a list that already matched as a set is left as is.
            assert set(rule.source_ips or []) == expected
            if set(old.source_ips or []) != expected:
                assert sorted(rule.source_ips or []) == sorted(expected)
            assert snapshot(rule)._replace(source_ips=None) == old._replace(
                source_ips=None
            )

    # A write happens iff some marked rule's sources differed as a set (a
    # reordered but identical list is not a change), and it carries every
    # rule, so it cannot delete one.
    changed = any(
        expected is not None and set(old.source_ips or []) != expected
        for old, expected in zip(before, scenario.expected, strict=True)
    )
    if changed:
        client.firewalls.set_rules.assert_called_once_with(fw, scenario.rules)
    else:
        client.firewalls.set_rules.assert_not_called()

    # Idempotent: a second run against the result writes nothing.
    client.reset_mock()
    assert update_firewall(client, fw, scenario.cf, project_index=1) is True
    client.firewalls.set_rules.assert_not_called()


@settings(deadline=None)
@given(scenarios())
def test_update_firewall_reports_failed_write(scenario: Scenario) -> None:
    """A failed write is reported as failure; a no-op run still succeeds."""
    client = MagicMock()
    client.firewalls.set_rules.side_effect = APIException(
        code="server_error", message="boom", details=None
    )
    fw = Firewall(name="fw", rules=scenario.rules)

    result = update_firewall(client, fw, scenario.cf, project_index=1)

    assert result is (client.firewalls.set_rules.call_count == 0)
