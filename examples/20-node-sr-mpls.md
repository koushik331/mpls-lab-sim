# Example: 20-node SR-MPLS partial mesh

```bash
python generate_topology.py \
  --nodes 20 \
  --topology mesh \
  --control-plane sr-mpls \
  --output out/sr20/

cd out/sr20
sudo containerlab deploy
```

## What to poke at

```bash
# ISIS adjacencies.
docker exec -it clab-mpls-lab-R1 vtysh -c "show isis neighbor"

# SR global block + local labels.
docker exec -it clab-mpls-lab-R1 vtysh -c "show mpls table"

# Prefix-SID for R15's loopback should be 16015.
docker exec -it clab-mpls-lab-R1 vtysh -c "show isis segment-routing prefix-sid"
```

## Memory/CPU notes

20 FRR containers comfortably fit in ~4 GB of RAM on a modern laptop.
If your machine struggles, drop to `--nodes 12`.
