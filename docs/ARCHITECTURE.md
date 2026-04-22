# Architecture notes

This doc sketches how `mpls-lab-sim` is organized.

## Layers

```
┌───────────────────────────────────────────────────────────────┐
│  CLI (generate_topology.py)                                   │
│   └─ parses flags, picks builder + template set               │
├───────────────────────────────────────────────────────────────┤
│  Builders                                                     │
│   ring / mesh / dual-plane                                    │
│   – produce an in-memory Topology(routers, links)             │
│   – handle IP + loopback + ISIS SYSID allocation              │
├───────────────────────────────────────────────────────────────┤
│  Templates (Jinja2)                                           │
│   clab_base.yml.j2     – containerlab topology YAML           │
│   frr_daemons.j2       – FRR daemons file (shared)            │
│   frr_ldp.conf.j2      – per-router OSPF + LDP                │
│   frr_rsvp-te.conf.j2  – per-router OSPF-TE                   │
│   frr_sr-mpls.conf.j2  – per-router ISIS-SR                   │
├───────────────────────────────────────────────────────────────┤
│  Output directory                                             │
│   clab.yml, daemons, R1.conf..RN.conf, README.md              │
└───────────────────────────────────────────────────────────────┘
```

## Why Jinja instead of a big DSL

The templates *look like* real FRR configs because that's what they are.
They're Jinja'd only where we have to splice in IP addresses and
interface names. This keeps reviews possible — you can diff two generated
configs and understand the difference without learning a DSL.

For larger-scale topology generators, the right answer is still Jinja for
the leaf configs, but with a structured intermediate representation (IR)
above Jinja so the IR can be serialized, versioned, and diffed. This repo
doesn't need that; a toy lab is fine expressing the topology directly as
Python objects.

## Scaling beyond this repo

If you need to go beyond what one-container-per-router on Docker can
manage, you'll want:

- A **structured IR** (protobuf or JSON Schema) for the topology — so
  IR → deployment-config is a pure function and you can diff IRs.
- An **orchestrator** that knows how to place containers/VMs across hosts
  and wire their L2 via VXLAN or SR-v6 over a real fabric.
- A **failure-injection harness** — not just link-down but BFD-driven
  flap sequences, MTU black-holing, asymmetric latency.
- **Telemetry extraction** — every sim run dumps gNMI traces so you can
  diff convergence events against a modeled expectation.
- **Test harness** that runs in CI, not on a laptop.

This repo deliberately stops at the first layer. If you're building
something that needs the other four, talk to me.

## Extending

Adding a new control plane is straightforward:

1. Add a new `frr_<name>.conf.j2` template.
2. Add `<name>` to the `--control-plane` click choice.
3. Update `frr_daemons.j2` to enable the daemons your control plane needs.
4. Optional: add a smoke test that shells into `R1` and checks the right
   adjacencies are up.

Adding a new topology shape is even smaller — write a `_build_X(n)`
function that returns a `Topology`, and register it in
`TOPOLOGY_BUILDERS`.
