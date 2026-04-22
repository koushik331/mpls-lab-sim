# mpls-lab-sim

**Containerlab topology generator for MPLS labs.** Emits a ready-to-deploy
`clab.yml` plus per-router FRRouting configs for N-node rings, partial meshes,
and dual-plane fabrics. Choose your control plane: **LDP**, **RSVP-TE** (with
FRR node protection), or **SR-MPLS** with ISIS.

## Why another topology generator?

Because the ones I found either (a) hard-code specific vendors, (b) only
emit IPv4-unicast-BGP labs that don't actually exercise MPLS, or (c) dump
thousands of lines of unreadable YAML. This one stays small, uses FRRouting
everywhere, and produces configs you can diff against.

## Install

Requires Python 3.10+ and [containerlab](https://containerlab.dev/).

```bash
git clone https://github.com/koushik331/mpls-lab-sim.git
cd mpls-lab-sim
pip install -r requirements.txt
```

## Quickstart: a 10-node LDP ring

```bash
# Generate config
python generate_topology.py \
  --nodes 10 \
  --topology ring \
  --control-plane ldp \
  --output out/ldp10/

# Deploy with containerlab (requires Docker + clab installed)
cd out/ldp10
sudo containerlab deploy

# From any router, verify LDP adjacencies are up
docker exec -it clab-mpls-lab-R1 vtysh -c "show mpls ldp neighbor"

# Tear it down when done
sudo containerlab destroy
```

## Topologies supported

| Name | Description | Min nodes |
|------|-------------|-----------|
| `ring` | Closed ring — each router connected to 2 neighbors. Good for convergence tests. | 3 |
| `mesh` | Partial mesh — each router connected to ~log(N) others. | 4 |
| `dual-plane` | Two parallel rings sharing PE endpoints. Mimics core dual-plane designs. | 8 |

## Control planes supported

- **`ldp`** — OSPF for IGP, LDP for label distribution. The RFC-6445 FRR MIB world.
- **`rsvp-te`** — OSPF-TE + RSVP tunnels with FRR node protection. Exercises the RFC-7420 PCEP-adjacent mechanics.
- **`sr-mpls`** — ISIS-SR with prefix SIDs. Modern Segment Routing.

Mixed deployments (e.g., LDP + SR) are a TODO.

## Output layout

```
out/ldp10/
├── clab.yml                # Containerlab topology file
├── R1.conf ... R10.conf    # FRRouting per-router configs
├── daemons                 # FRR daemons file, same for all routers
└── README.md               # What this lab is + how to poke at it
```

You can edit the per-router `.conf` files directly — they're just
FRR-style config text, not generated-code ickiness.

## Under the hood

The generator is two files:

- `generate_topology.py` — builds the logical graph (ring/mesh/dual-plane),
  assigns loopback + p2p IPs, routes configs through Jinja templates.
- `templates/` — one Jinja template per control-plane flavor + one per role
  (P, PE, RR). You can add a new control plane by dropping a new template
  and registering it in the small plugin dict at the bottom of the script.

## Scaling hints

| Scale | Notes |
|------:|-------|
| up to 10 nodes | Runs fine on a laptop with 8 GB RAM. |
| 10–30 nodes | Use a 16+ GB dev box; start containers staggered with `--max-workers`. |
| > 30 nodes | Point the generator at a real orchestrator, not a single-host Docker. |

## License

MIT.

## Who built this

[Kiran Koushik Agrahara Sreenivasa](https://www.linkedin.com/in/kiran-koushik-agrahara-sreenivasa/) — IETF RFC author/editor covering MPLS-TE FRR ([RFC 6445](https://datatracker.ietf.org/doc/html/rfc6445)), VPLS ([RFC 7257](https://datatracker.ietf.org/doc/html/rfc7257)), PCEP ([RFC 7420](https://datatracker.ietf.org/doc/html/rfc7420)), and Syslog YANG ([RFC 9742](https://datatracker.ietf.org/doc/rfc9742/)).

---

*Full architecture notes are in [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).*
