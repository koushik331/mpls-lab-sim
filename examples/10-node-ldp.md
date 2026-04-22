# Example: 10-node LDP ring

```bash
python generate_topology.py \
  --nodes 10 \
  --topology ring \
  --control-plane ldp \
  --output out/ldp10/

cd out/ldp10
sudo containerlab deploy
```

## What to poke at

```bash
# OSPF adjacencies should all be FULL.
docker exec -it clab-mpls-lab-R1 vtysh -c "show ip ospf neighbor"

# LDP should see two neighbors per router (ring).
docker exec -it clab-mpls-lab-R1 vtysh -c "show mpls ldp neighbor"

# Verify label-switched paths exist between loopbacks.
docker exec -it clab-mpls-lab-R1 vtysh -c "show mpls ldp binding"

# End-to-end MPLS traceroute (R1 → R6, across half the ring).
docker exec -it clab-mpls-lab-R1 vtysh -c "traceroute mpls 10.255.0.6"
```

## Failure drill

```bash
# Break the R3↔R4 link; watch LDP withdraw and OSPF reroute.
docker exec -it clab-mpls-lab-R3 ip link set eth2 down

# ~2 seconds later, check label bindings have shifted.
docker exec -it clab-mpls-lab-R1 vtysh -c "show mpls ldp binding"
```

Bring it back up with `ip link set eth2 up` when you're done.

## Teardown

```bash
sudo containerlab destroy
```
