"""The estate: the trusted inventory the filter predicts against.

Hosts carry a criticality tier (0 is the most critical) and may belong to a
redundancy group, a set of hosts that provide one service between them. The
inventory, the account list and the protected destinations are configuration
the defender owns. Nothing in them is read from telemetry.

``generate`` builds a synthetic estate for the simulator. Its shape (a small
tier-0 core, grouped servers, a large workstation fleet) is a modelling
choice, not a measurement of any real network.
"""
from __future__ import annotations

import ipaddress
import random
import re
from dataclasses import dataclass, field
from typing import Mapping


@dataclass(frozen=True)
class Host:
    name: str
    tier: int
    group: str | None = None


@dataclass(frozen=True)
class Account:
    name: str
    privileged: bool = False
    admin: bool = False


_DEST = re.compile(r"^[a-z0-9]([a-z0-9.:/_-]*[a-z0-9])?$")


def _network(text: str):
    try:
        return ipaddress.ip_network(text, strict=False)
    except ValueError:
        return None


@dataclass(frozen=True)
class Estate:
    hosts: Mapping[str, Host] = field(default_factory=dict)
    accounts: Mapping[str, Account] = field(default_factory=dict)
    protected: tuple[str, ...] = ()

    def groups(self) -> dict[str, frozenset[str]]:
        cached = self.__dict__.get("_groups")
        if cached is not None:
            return cached
        out: dict[str, set[str]] = {}
        for host in self.hosts.values():
            if host.group is not None:
                out.setdefault(host.group, set()).add(host.name)
        result = {g: frozenset(m) for g, m in out.items()}
        object.__setattr__(self, "_groups", result)  # the inventory is immutable
        return result

    def admins(self) -> frozenset[str]:
        return frozenset(a.name for a in self.accounts.values() if a.admin)

    def is_protected(self, destination: object) -> bool:
        """Would blocking ``destination`` cut a protected destination?

        Fails closed: anything that is not a plain address, network or domain
        name counts as protected. A network is protected if it overlaps a
        protected address; a domain if it is a protected domain, one of its
        subdomains, or a parent that contains it.
        """
        if not isinstance(destination, str):
            return True
        dest = destination.strip().lower().rstrip(".")
        if not dest or not _DEST.match(dest):
            return True
        net = _network(dest)
        for entry in self.protected:
            entry_net = _network(entry)
            if net is not None and entry_net is not None:
                if net.version == entry_net.version and net.overlaps(entry_net):
                    return True
            elif net is None and entry_net is None:
                if dest == entry or dest.endswith("." + entry) or entry.endswith("." + dest):
                    return True
        if net is None and ("/" in dest or ":" in dest):
            return True  # neither a network nor a bare domain
        return False


def generate(seed: int, n_hosts: int = 300) -> Estate:
    """A synthetic estate of ``n_hosts`` hosts, the same for the same seed."""
    if n_hosts < 60:
        raise ValueError("the generator needs at least 60 hosts")
    rng = random.Random(f"estate-{seed}-{n_hosts}")
    hosts: dict[str, Host] = {}

    def add(prefix: str, count: int, tier: int, group: str | None) -> None:
        for i in range(1, count + 1):
            name = f"{prefix}-{i:02d}"
            hosts[name] = Host(name, tier, group)

    # Tier 0: identity, the payment path and the core database.
    add("dc", rng.choice([2, 3]), 0, "directory")
    add("pay-gw", 2, 0, "payment-gateway")
    add("coredb", rng.choice([2, 3]), 0, "core-database")
    add("ca", 1, 0, None)
    # Tier 1: servers, mostly in pools.
    n_servers = max(20, n_hosts // 6)
    pools = ["web", "app", "mail", "file", "build", "vpn", "siem", "backup"]
    left = n_servers
    for pool in pools:
        size = min(left, rng.choice([2, 2, 3, 4]))
        if size >= 2:
            add(pool, size, 1, pool)
            left -= size
    add("srv", max(0, left), 1, None)
    # Tier 2: workstations.
    add("ws", n_hosts - len(hosts), 2, None)

    accounts: dict[str, Account] = {}
    for name in hosts:
        if name.startswith("ws-"):
            accounts[f"u-{name[3:]}"] = Account(f"u-{name[3:]}")
    for i in range(1, rng.choice([3, 4, 5]) + 1):
        accounts[f"adm-{i:02d}"] = Account(f"adm-{i:02d}", privileged=True, admin=True)
    for svc in ("svc-backup", "svc-deploy", "svc-siem", "svc-scan"):
        accounts[svc] = Account(svc, privileged=True)

    protected = (
        "10.0.0.53", "10.0.0.54",            # internal resolvers
        "10.0.10.0/24",                       # management network
        "updates.vendor.example", "idp.example", "processor.bank.example",
        "198.51.100.10",                      # payment processor endpoint
    )
    return Estate(hosts, accounts, protected)
