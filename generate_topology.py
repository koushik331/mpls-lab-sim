#!/usr/bin/env python3
"""
mpls-lab-sim — containerlab topology generator for MPLS labs.

Generates a containerlab `clab.yml`, an FRR `daemons` file, and a per-router
FRRouting config (`R1.conf` .. `RN.conf`) for one of three topology shapes
(ring / mesh / dual-plane) crossed with one of three control planes
(LDP / RSVP-TE / SR-MPLS).

Usage:

    python generate_topology.py \\
        --nodes 10 --topology ring --control-plane ldp \\
        --output out/ldp10/
"""
from __future__ import annotations

import math
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, List

import click
from jinja2 import Environment, FileSystemLoader, StrictUndefined


# ---------------------------------------------------------------------------
# Data model
# ---------------------------------------------------------------------------

@dataclass
class RouterLink:
    """View of a link from one router's perspective (for templating)."""
    iface: str        # e.g. "eth1"
    peer: str         # e.g. "R2"
    my_ip: str        # e.g. "10.1.0.1"
    peer_ip: str      # e.g. "10.1.0.2"
    subnet: str       # e.g. "10.1.0.0/30"
    prefixlen: int    # e.g. 30


@dataclass
class Link:
    """A bidirectional link between two routers."""
    a_router: str
    a_iface: str
    b_router: str
    b_iface: str
    a_ip: str = ""
    b_ip: str = ""
    subnet: str = ""
    prefixlen: int = 30


@dataclass
class Router:
    name: str
    id: int
    loopback: str = ""
    isis_sysid: str = ""
    sr_sid: int = 0
    links: List[RouterLink] = field(default_factory=list)


@dataclass
class Topology:
    routers: List[Router] = field(default_factory=list)
    links: List[Link] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Topology builders
# ---------------------------------------------------------------------------

def _new_router(i: int) -> Router:
    # Loopback 10.255.0.<id>
    # ISIS SYSID encodes the router id: e.g. R1 -> 1720.1600.0001
    sysid = f"49.0001.1720.1600.{i:04d}.00"
    return Router(
        name=f"R{i}",
        id=i,
        loopback=f"10.255.0.{i}",
        isis_sysid=sysid,
        sr_sid=i,  # prefix-SID index; label becomes 16000 + i
    )


def _next_iface(router: Router) -> str:
    # eth0 is the management side in containerlab; data-plane starts at eth1.
    return f"eth{len(router.links) + 1}"


def _add_link(topo: Topology, a: Router, b: Router, link_seq: int) -> None:
    a_iface = _next_iface(a)
    b_iface = _next_iface(b)
    subnet_prefix = f"10.{link_seq}.0"
    a_ip = f"{subnet_prefix}.1"
    b_ip = f"{subnet_prefix}.2"
    subnet = f"{subnet_prefix}.0/30"

    topo.links.append(
        Link(
            a_router=a.name, a_iface=a_iface,
            b_router=b.name, b_iface=b_iface,
            a_ip=a_ip, b_ip=b_ip,
            subnet=subnet, prefixlen=30,
        )
    )
    a.links.append(RouterLink(
        iface=a_iface, peer=b.name,
        my_ip=a_ip, peer_ip=b_ip,
        subnet=subnet, prefixlen=30,
    ))
    b.links.append(RouterLink(
        iface=b_iface, peer=a.name,
        my_ip=b_ip, peer_ip=a_ip,
        subnet=subnet, prefixlen=30,
    ))


def _build_ring(n: int) -> Topology:
    if n < 3:
        raise click.BadParameter("ring needs >= 3 nodes")
    topo = Topology()
    topo.routers = [_new_router(i) for i in range(1, n + 1)]

    link_seq = 1
    for i in range(n):
        a = topo.routers[i]
        b = topo.routers[(i + 1) % n]
        _add_link(topo, a, b, link_seq)
        link_seq += 1
    return topo


def _build_mesh(n: int) -> Topology:
    """Partial mesh: each router connects to ~log2(N) others."""
    if n < 4:
        raise click.BadParameter("mesh needs >= 4 nodes")
    topo = Topology()
    topo.routers = [_new_router(i) for i in range(1, n + 1)]

    degree = max(2, int(math.ceil(math.log2(n))))
    seen = set()
    link_seq = 1

    # First ensure connectivity via a ring
    for i in range(n):
        a = topo.routers[i]
        b = topo.routers[(i + 1) % n]
        key = tuple(sorted((a.name, b.name)))
        if key not in seen:
            _add_link(topo, a, b, link_seq)
            seen.add(key)
            link_seq += 1

    # Then add chord links until each router has ~degree neighbors
    for i in range(n):
        a = topo.routers[i]
        step = 2
        while len(a.links) < degree and step < n:
            j = (i + step) % n
            b = topo.routers[j]
            key = tuple(sorted((a.name, b.name)))
            if key not in seen:
                _add_link(topo, a, b, link_seq)
                seen.add(key)
                link_seq += 1
            step += 1
    return topo


def _build_dual_plane(n: int) -> Topology:
    """
    Two parallel rings of size n/2 sharing PE endpoints.

    PE1 ─── P-plane-A ─── PE2
       │                     │
       └─── P-plane-B ───────┘
    """
    if n < 8 or n % 2 != 0:
        raise click.BadParameter("dual-plane needs an even number >= 8")

    topo = Topology()
    topo.routers = [_new_router(i) for i in range(1, n + 1)]

    pe_count = 2
    pe = topo.routers[:pe_count]            # PE1, PE2
    plane_size = (n - pe_count) // 2
    plane_a = topo.routers[pe_count:pe_count + plane_size]
    plane_b = topo.routers[pe_count + plane_size:]

    link_seq = 1

    def _chain(nodes):
        nonlocal link_seq
        for i in range(len(nodes) - 1):
            _add_link(topo, nodes[i], nodes[i + 1], link_seq)
            link_seq += 1

    # Plane A: PE1 - A_chain - PE2
    if plane_a:
        _add_link(topo, pe[0], plane_a[0], link_seq); link_seq += 1
        _chain(plane_a)
        _add_link(topo, plane_a[-1], pe[1], link_seq); link_seq += 1

    # Plane B: PE1 - B_chain - PE2
    if plane_b:
        _add_link(topo, pe[0], plane_b[0], link_seq); link_seq += 1
        _chain(plane_b)
        _add_link(topo, plane_b[-1], pe[1], link_seq); link_seq += 1

    return topo


TOPOLOGY_BUILDERS: dict[str, Callable[[int], Topology]] = {
    "ring": _build_ring,
    "mesh": _build_mesh,
    "dual-plane": _build_dual_plane,
}


# ---------------------------------------------------------------------------
# Rendering
# ---------------------------------------------------------------------------

TEMPLATE_DIR = Path(__file__).parent / "templates"

CONTROL_PLANE_TEMPLATE = {
    "ldp":     "frr_ldp.conf.j2",
    "rsvp-te": "frr_rsvp-te.conf.j2",
    "sr-mpls": "frr_sr-mpls.conf.j2",
}


def _render_all(topo: Topology, control_plane: str, output_dir: Path) -> None:
    env = Environment(
        loader=FileSystemLoader(str(TEMPLATE_DIR)),
        undefined=StrictUndefined,
        trim_blocks=True,
        lstrip_blocks=True,
    )

    output_dir.mkdir(parents=True, exist_ok=True)

    # clab.yml
    clab_tpl = env.get_template("clab_base.yml.j2")
    (output_dir / "clab.yml").write_text(clab_tpl.render(topology=topo))

    # daemons (shared across all routers)
    daemons_tpl = env.get_template("frr_daemons.j2")
    (output_dir / "daemons").write_text(daemons_tpl.render(control_plane=control_plane))

    # Per-router FRR configs
    router_tpl = env.get_template(CONTROL_PLANE_TEMPLATE[control_plane])
    for r in topo.routers:
        (output_dir / f"{r.name}.conf").write_text(router_tpl.render(router=r))

    # Quickstart README
    readme = output_dir / "README.md"
    readme.write_text(
        f"# Generated lab: {len(topo.routers)}-node "
        f"({control_plane}) {len(topo.links)} links\n\n"
        "```bash\n"
        "sudo containerlab deploy -t clab.yml\n"
        f"docker exec -it clab-mpls-lab-R1 vtysh\n"
        "```\n"
    )


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

@click.command()
@click.option("--nodes", type=int, required=True, help="Number of routers to generate.")
@click.option(
    "--topology",
    type=click.Choice(sorted(TOPOLOGY_BUILDERS.keys())),
    required=True,
    help="Topology shape.",
)
@click.option(
    "--control-plane",
    "control_plane",
    type=click.Choice(sorted(CONTROL_PLANE_TEMPLATE.keys())),
    required=True,
    help="MPLS control plane.",
)
@click.option(
    "--output",
    type=click.Path(file_okay=False, path_type=Path),
    required=True,
    help="Output directory for clab.yml, daemons, and per-router configs.",
)
def main(nodes: int, topology: str, control_plane: str, output: Path) -> None:
    builder = TOPOLOGY_BUILDERS[topology]
    topo = builder(nodes)
    _render_all(topo, control_plane, output)
    click.echo(
        f"Generated {len(topo.routers)}-router {topology} ({control_plane}) "
        f"topology in {output}/"
    )


if __name__ == "__main__":
    main()
