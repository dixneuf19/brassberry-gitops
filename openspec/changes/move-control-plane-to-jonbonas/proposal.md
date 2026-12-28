## Why

brassberry-24 is the only k0s controller and also a worker: a Raspberry Pi 4 with 3.7 GB of memory, no swap, and a kube-apiserver that alone holds 1.5 to 1.9 GB. On 2026-12-23 and 24 one extra DaemonSet pod pushed its page cache out. Load stayed between 20 and 37 for most of a day, etcd failed its health check, the API went down and Argo CD could not sync the fix. On 2026-12-26 the node is still fragile: its 5 minute load peaked at 39 in the last 24 hours, its available memory bottomed at 0.56 GB over 7 days, and the API server's p99 etcd request time over 6 hours sits in the top histogram bucket.

The control plane has to leave the Pi. This change records where it goes, why it is not highly available, and how to get there.

## What Changes

- New controller-only VM `k8s-cp-1` on jonbonas (Proxmox VM 220, `192.168.1.60`), created by `terraform/proxmox`: 2 vCPU, 6 GiB, 40 GiB on `fastpool`. It runs the k0s controller and a single etcd member, no kubelet.
- The cluster is **rebuilt**, not migrated in place: a new k0s cluster is bootstrapped on `k8s-cp-1`, the four other nodes join it as workers, Argo CD redeploys everything from git, and data is re-attached or restored.
- Workers reach the API through a stable name over the LAN, `k8s-api.home.arpa`, set with `spec.api.externalAddress`. Tailscale stays for admin access (kubectl, SSH) and for the oracle-arm entry point, and is no longer needed for the control plane to start.
- brassberry-24 becomes a plain worker, after a soak period during which its old control plane stays on disk as a rollback.
- `local-path` volumes get deterministic directories (`<namespace>/<pvc>`), like `nfs-jonbonas` already has, so a new cluster finds existing data by name. The class moves to `Retain`, so deleting a PVC never deletes data.
- CNPG clusters are restored from their barman object store with a new `serverName`.
- The control plane has no offsite backup of its own: the rebuild is the recovery procedure. A Proxmox backup job copies the VM to `tank` as a shortcut for losing only the VM or the NVMe.
- **Not doing:** a three-controller HA control plane over Tailscale, Talos, an in-place controller swap. The reasons are in `design.md`.

## Capabilities

### New Capabilities

- `control-plane`: where the k0s control plane runs, how nodes and admins reach it, how it is backed up.
- `cluster-rebuild`: what a rebuild from git, Bitwarden and backups must bring back, and how persistent data is found again.

### Modified Capabilities

None. `openspec/specs/` is empty.

## Impact

- **jonbonas:** one more VM on `fastpool`. It has 31 GiB of memory and its available memory did not go below 9.4 GiB in the last 7 days.
- **Terraform:** `terraform/proxmox` gains the VM (applied by hand). `terraform/cloud` tags the new node on the tailnet.
- **Ansible:** `k8s-cp-1` in the inventory, the API name in `/etc/hosts` on every node.
- **k0sctl:** `cluster/k0sctl.yaml` is rewritten for the new cluster.
- **GitOps:** `local-path-provisioner` upgraded with a `pathPattern` and `Retain`, the three CNPG `Cluster` manifests switch to `bootstrap.recovery`, no app pinned to brassberry-24.
- **Downtime:** one planned window of a few hours with every app down. The length is an estimate until the rehearsal measures it.
- **Clients:** the cluster CA changes, so every kubeconfig is reissued.
- **Open PRs:** #1838 (CNPG restore drill) and #1749 (backup strategy) are prerequisites in spirit. #1967 (Prometheus on k8s-worker-1), #2073 (memory requests), #2034 (LAN network as code) and #1819 (tailnet tags) are easier to land before the window. #2027 and #1917 (k0s upgrades) wait until after it.
