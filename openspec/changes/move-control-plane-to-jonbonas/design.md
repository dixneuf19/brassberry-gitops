## Context

The cluster is k0s v1.36.6 on five nodes, all at home on the same LAN: brassberry-24 (controller+worker, Pi 4, 3.7 GB), brassberry-25 and 26 (Pi 4, 3.7 GB), brassberry-27 (Pi 4, 7.6 GB) and k8s-worker-1 (amd64 VM on jonbonas, 4 vCPU, 8 GB). oracle-arm is not a cluster node. It is the public entry point and forwards TCP to the NodePorts over Tailscale.

`spec.api.address` is the Tailscale address of brassberry-24, a leftover from the time cloud VMs were workers. Every kubelet therefore needs Tailscale to reach an API server that sits on its own LAN.

Sources are marked as **measured** (read-only checks on 2026-12-26), **read** (upstream docs or source, fetched the same day) or **assumed**.

### Measurements

| What | Value |
|---|---|
| brassberry-24, max 5 min load over 24 h | 39 |
| brassberry-24, min available memory over 7 d | 0.56 GB |
| API server p99 etcd request time over 6 h | above the last histogram bucket (8 s) |
| k8s-worker-1 to brassberry-24, LAN | 0.6 ms |
| k8s-worker-1 to brassberry-24, Tailscale | 11 ms average, 170 ms max |
| k8s-worker-1 to oracle-arm, Tailscale (direct path) | 4.8 ms average, 12.7 ms max |
| jonbonas | 8 threads, 31 GiB, min available 9.4 GiB over 7 d |
| etcd members | 1 (brassberry-24) |
| etcd WAL fsync and backend commit latency | not scraped today, unknown |

Not measured: disk latency on any candidate (no benchmark was run on the fragile controller), and anything from inside jonbonas or oracle-arm (no shell access from the session that wrote this).

### Persistent data (measured)

| Class | Bound volumes | Where | Found again by a new cluster? |
|---|---|---|---|
| `nfs-jonbonas` | 11 | jonbonas `tank/data/<namespace>/<pvc>` | Yes, by name: the class has `pathPattern` and the provisioner only does `MkdirAll` on the target (read) |
| static NFS PVs | 2 | immich library, media | Yes, the PVs are in git |
| `local-path`, plain | 6 | k8s-worker-1 `/opt/local-path-provisioner/pvc-<uid>_<ns>_<pvc>` | No, the directory name holds the old PVC UID |
| `local-path`, CNPG | 3 | same (immich, playground, spliit) | No, and CNPG does not document adopting an existing PGDATA (read) |
| `local-path`, Prometheus | 1 | brassberry-27, USB HDD | No. #1967 moves it to k8s-worker-1. The history is copied if cheap, dropped otherwise |
| `nfs-client` | 0 bound, 79 `Released` | brassberry-25 | Not needed. Old data to sort out separately |

Total `local-path` data on k8s-worker-1: 8.7 GB. No node carries a custom label, and the only taint is the master taint on brassberry-24, so there is no node metadata to recreate.

## Goals / Non-Goals

**Goals:**

- The control plane runs on hardware with memory and disk to spare, and shares it with no workload.
- A workload problem on a Pi cannot take the API down.
- The control plane starts without Tailscale.
- Losing the controller VM is recoverable in a known time, and that has been tried: by rebuilding the cluster, or faster from a local copy of the VM.
- The API address is a name that can move to another host, or to a load balancer, without touching the workers again.

**Non-Goals:**

- Surviving a jonbonas outage with a working API. Pods already running on the Pis keep running, frozen, as they did on 2026-12-20 and 21. Accepted by the owner.
- A highly available control plane.
- Changing the worker OS, the CNI or the storage layout beyond what the migration needs.
- Buying hardware.

## Decisions

### One controller VM on jonbonas, not three controllers

What each option survives:

| | Pi lost | jonbonas lost | oracle-arm lost | Home internet lost |
|---|---|---|---|---|
| One VM on jonbonas | yes | no | yes | yes |
| Three controllers (jonbonas VM, brassberry-27, oracle-arm) | yes | on paper | yes | yes, 2 of 3 are at home |

The three-controller idea is rejected for now:

- **It does not fix the incident.** The cause was a 1.9 GB API server next to workloads on a 3.7 GB Pi. A dedicated VM fixes that. Two more members do not.
- **A jonbonas outage already stops most of what matters.** k8s-worker-1 (all three Postgres clusters, Loki, every `local-path` volume) and the NFS volumes behind most apps live there. A surviving API would have little to schedule.
- **Both extra members are weak.** The Pi member would run a second API server and put etcd fsync on USB storage. The Oracle member lives on a VM that Burrito replaces blue/green whenever its userdata changes, which destroys its etcd data. With one weak member down, the cluster is one failure from losing quorum, and a lost quorum is harder to recover than a single node (`--force-new-cluster` is "strongly discouraged", read).
- **It needs a load balancer.** k0s asks for a TCP load balancer on 6443, 8132 and 9443 for HA, or node-local load balancing. The keepalived VIP of k0s control plane load balancing must be routable by every node, so it cannot span home and Oracle (read).
- **The network is not the obstacle.** etcd wants an election timeout of at least 10 times the round trip. 5 ms to Oracle is far inside the 1000 ms default (read, measured). If HA comes back later, the WAN link is fine and the members are the problem.

A cheap path to HA later would be two more small x86 machines at home on the LAN, not Pis and not a cloud VM. Nothing in this design blocks it.

### Controller only, no kubelet

`role: controller`. k0s runs no kubelet or container engine on controllers by default (read), so no DaemonSet, no pod and no image can land there. The k0s docs call `controller+worker` "recommended only as test/dev/POC environments".

Sizing: 2 vCPU, 6 GiB, 40 GiB on `fastpool` (NVMe). The API server uses 1.9 GB today with 106 CRDs and etcd about 125 MB, so 6 GiB leaves the page cache that the Pi never had. etcd's guidance of p99 WAL fsync under 10 ms is to be verified on the VM before the cutover.

Ubuntu with Ansible, like k8s-worker-1, not NixOS: k0sctl drives hosts over SSH and installs its own binary, and the existing playbooks apply as they are.

### Rebuild, not an in-place swap

Three paths were checked against the k0s v1.36.6 docs and source and the k0sctl source.

**In-place swap** (join `k8s-cp-1` as a second controller, then remove brassberry-24). What is and is not supported, since the owner remembered it as unsupported:

- Adding a controller **is** supported: "k0sctl can only add more nodes to the cluster. It cannot remove existing nodes."
- Changing a role **is not**: k0sctl fails with "role change is not supported". brassberry-24 would have to be reset to become a worker.
- Removing a controller is only done through `reset: true`, and the documented procedure is for three or more controllers.
- Going from two etcd members to one was broken in v1.34 and v1.35 and fixed for v1.36. The maintainers note they "usually have in-place upgrades in mind when testing".
- Workers keep the API address in `/var/lib/k0s/kubelet.conf`. The docs say they "cannot currently be re-configured". Node-local load balancing would have to be rolled out first.

Rejected: during the two-member window the cluster needs both members, and one of them is the Pi that hangs. Every step is supported on paper and the sequence is tested by nobody.

**Backup and restore onto the new VM** (`k0s backup`, then `k0sctl apply --restore-from`). It would keep every object, so volumes, certificates and secrets would need no work. Rejected for now: restoring onto another node "was never designed" in v1.36 (k0s issue 7876), the fix is milestoned for v1.37, and the workers would still need a hand edit of `kubelet.conf`, which is an inference from the code and not a documented procedure. It stays a valid alternative after an upgrade to v1.37, at the price of keeping two years of leftovers (79 released PVs among them).

**Rebuild** (chosen):

- Every step is an ordinary, documented operation: `k0sctl apply` on clean hosts, Argo CD bootstrap, CNPG recovery, PVC provisioning.
- It can be rehearsed end to end beside the live cluster.
- The old control plane stays intact and stopped on brassberry-24 until the new cluster has proven itself.
- With a single controller, rebuilding from git, Bitwarden and backups **is** the disaster recovery procedure. Doing it once on purpose is the test of that procedure.
- The owner has done it before and accepts a window of several hours.

The cost is the data: ten `local-path` volumes do not come back by themselves. The next two decisions deal with them.

### Deterministic `local-path` directories

`local-path-provisioner` is at v0.0.23. From v0.0.27 the StorageClass takes a `pathPattern` parameter, a Go template (read). The new cluster's class uses `{{ .PVC.Namespace }}/{{ .PVC.Name }}`. Its setup step is `mkdir -m 0777 -p`, so an existing directory is reused (inferred from the manifest, to confirm in the rehearsal).

During the window each plain `local-path` directory is renamed once, on the node, from `pvc-<uid>_<ns>_<pvc>` to `<ns>/<pvc>`. The new PVC, created by the same chart with the same name, lands on it. No static PV, no `claimRef`, no race with the provisioner. After this change `local-path` behaves like `nfs-jonbonas`: data follows the PVC name across any future rebuild.

StorageClass parameters are immutable, so the upgrade and the pattern are merged during the window and never applied to the old cluster.

Alternative considered: pre-created static PVs with a `claimRef`. It works (a pre-bound PV binds even under `WaitForFirstConsumer`, read), but it is ten hand-written objects that Argo CD does not own, and it has to be redone at every rebuild.

The class also moves from `Delete` to `Retain`, decided by the owner. With `Delete` and a path pattern, removing a PVC would wipe the directory that the next PVC of the same name is meant to find. With `Retain` the directory stays, the old PV goes `Released`, and a new PVC of the same name gets a new PV on the same directory. Freeing space becomes a deliberate `rm` on the node, and released PVs are deleted by hand now and then. `nfs-jonbonas` already works this way. The reclaim policy of a StorageClass is immutable too, so this also lands in the window.

### CNPG clusters come back from the object store

Recovery from the barman object store is the only route the CNPG docs describe that fits. Adopting an existing PGDATA directory has no documented procedure (read).

For immich, playground and spliit:

- A final on-demand backup is taken once the apps are stopped, and the last WAL is confirmed archived.
- The `Cluster` manifest switches `bootstrap.initdb` to `bootstrap.recovery`, with an `externalClusters` entry carrying the old `serverName`.
- The plugin gets a **new** `serverName`. Without it the new cluster stays in "Setting up primary" with "Expected empty archive" (read). playground already carries one from an earlier restore.
- The old PGDATA directories are left untouched on k8s-worker-1 as a second copy until the soak ends.

#1838 gives the drill tool and has already proven the recovery for immich and spliit.

### A stable API name over the LAN

`spec.api.address` is the LAN address of `k8s-cp-1`. `spec.api.externalAddress` is a name, kept in `/etc/hosts` on every node by Ansible. `spec.api.sans` adds the Tailscale name of the VM.

- **Workers** use the name over the LAN. The API no longer waits for Tailscale, which removes the failure of 2026-12-21, when brassberry-24 rebooted with Tailscale logged out and the API could not bind.
- **Admins** (devbox, laptop) use a kubeconfig pointing at the Tailscale name, valid thanks to the SAN.
- **Moving the control plane later** is an Ansible change of one hosts entry, or pointing the name at a virtual IP if HA arrives.

Alternatives considered:

- *Node-local load balancing.* It follows controller changes by itself, but runs an Envoy on every worker, the Pis included, to balance over one backend. It is also incompatible with `externalAddress`, so it would close the virtual IP path.
- *Keeping the Tailscale address.* Keeps the boot dependency and the 170 ms spikes measured on the Pi's Tailscale path.
- *A public DNS record with a private address.* Makes cluster start depend on external DNS.

Proposed values: `k8s-cp-1` is Proxmox VM 220 at `192.168.1.60` (workers are in the 40s, devbox at 50, and the address did not answer a ping on 2026-12-26; to check against the Freebox DHCP range), and the name is `k8s-api.home.arpa`. `home.arpa` is reserved for home networks and never resolves on the public internet.

To verify in the rehearsal: that every component reading `externalAddress` resolves the name from the node's `/etc/hosts` (kubelet and host-network pods do; konnectivity-agent is the one to check). If it does not, the fallback is a record on the LAN resolver.

A worker outside the LAN stays possible, as the owner asked. On that node the hosts entry maps the same name to the Tailscale address of `k8s-cp-1`. The certificate is checked against the name, so it is valid over either path, and the API server listens on every interface. The node-to-node network (kube-router) for such a worker is a separate topic, as it was when cloud workers existed.

### etcd stays the datastore

k0s also supports kine with SQLite, which is lighter. etcd is kept: it is the default, the best tested path in k0s, and it keeps the door open to more controllers. The etcd on the VM is a new single member.

### No offsite backup of the control plane, a local VM copy instead

An earlier draft had a daily encrypted `k0s backup` sent offsite. It is dropped, on the owner's remark that it is redundant once the cluster is easy to rebuild:

- Everything in etcd is derived from git, Bitwarden and the data backups. The rebuild is the recovery procedure, and this change exercises it.
- The archive would hold the cluster CA keys and every Secret. Not creating it means one less sensitive object to encrypt, store and rotate.
- If jonbonas is lost entirely, the data volumes are lost with it and the recovery is a rebuild in any case. An etcd snapshot would describe volumes that no longer exist.

What a rebuild does not give is speed when **only the VM** is lost (a bad upgrade, a corrupted disk, the single `fastpool` NVMe dying while `tank` survives): it means resetting every worker and a window of hours. A Proxmox backup job covers that case for almost nothing: a daily `vzdump` of `k8s-cp-1` to the existing `tank-backups` storage, a few copies kept. Restoring it brings back the same VM with the same address and CA, and the workers reconnect untouched. Nothing leaves the house and nothing runs inside the VM. The copy is crash-consistent, which etcd is built to recover from.

One `k0s backup` of brassberry-24 is still taken by hand before the migration, as a rollback artifact, and deleted after the soak.

### Soak before brassberry-24 is reset

After the cutover brassberry-24 is left alone: k0s stopped, etcd data on disk. It carries the master taint today, so the cluster loses no schedulable capacity without it. After 7 days without a rollback it is reset and joins as a worker, which gives the cluster 3.7 GB more.

### Talos: assessed, not chosen

Talos 1.15 supports the Pi 4 (image factory, SD card) and Proxmox, and Oracle ARM as a community tier with a custom image import. Its control plane needs 2 GiB at least, 4 GiB recommended.

For this homelab it costs more than it gives:

- Every node is reinstalled. That is a rebuild plus an OS change in the same window.
- No SSH, no Ansible, no packages. What lives on the hosts today has to become an extension or a pod: tailscaled, the NFS server on brassberry-25 and 27, the USB disk mounts, node-exporter on the hosts, the journal and network playbooks.
- The repo's operating habits are SSH-based, down to the incident playbook ("freeze the culprit with pkill -STOP").
- It does not address the cause. A Talos control plane on a 3.7 GB Pi has the same memory problem, and a Talos VM on jonbonas has the same single point of failure.

It is a good fit for a cluster built for it from the start. A fair time to revisit is a hardware refresh that replaces the Pis.

## Risks / Trade-offs

- **jonbonas becomes the single point of failure for the API as well as for the data** → accepted. `fastpool` is a single NVMe: the daily VM copy on `tank` covers its loss, and the rehearsed rebuild covers the loss of jonbonas.
- **The rebuild procedure rots** once nobody has run it for a year → the runbook lives in the repo, and the rehearsal setup (controller plus a throwaway worker) can be replayed on scratch VMs.
- **A `local-path` rename goes wrong and a pod starts on an empty directory** → Proxmox snapshot of k8s-worker-1 before the window, a mapping generated from the live PVs and reviewed before use, and a check of each directory's content before the app starts.
- **`k0s reset` deletes mounted data.** A v1.29 issue reports volumes wiped under the kubelet directory (k0s issue 4318) → drain every node first, check that nothing is mounted under `/var/lib/k0s`, and only then reset. `/opt/local-path-provisioner` is outside the paths that reset removes (inferred from source).
- **CNPG recovery fails or misses the last transactions** → drill before the window, final backup with the apps stopped, old PGDATA kept on disk.
- **Let's Encrypt limits** → about 25 public certificates. Re-issuing the same names counts as renewals and is exempt from the 50 per domain limit, but 5 per identical name set per week still applies (read), so a repeated cutover could hit it. TLS secrets and the ACME account key are exported before the window and restored before the `Certificate` objects, as cert-manager's backup docs recommend.
- **Something lives only in etcd** → audit Secrets and ConfigMaps not owned by Argo CD, External Secrets, cert-manager or Helm before the window. The known one is the Bitwarden machine account token, created by hand at bootstrap.
- **Rollback after apps took writes loses those writes** → the go or no-go decision is taken inside the window, before the entry point is reopened. After that the way is forward.
- **The Pi keeps failing before the window** → the first task group is independent of the rest and reduces that risk now.
- **The rehearsal disturbs the live cluster** (same MetalLB addresses, same NFS directories) → the rehearsal syncs a reduced app set with scratch names and no LoadBalancer service.

## Migration Plan

Stages, each with its test and rollback, are in `tasks.md`. In short:

1. **Stabilize** brassberry-24 and take a first `k0s backup`. Useful whatever comes next.
2. **Prepare**: backups and drills, audit of etcd-only state, PRs that are easier to land first.
3. **Build** `k8s-cp-1`, check its disk latency.
4. **Rehearse** the bootstrap on `k8s-cp-1` with a throwaway worker VM, then wipe both.
5. **Cut over** in one window: stop, snapshot, reset the workers, bootstrap, re-attach, restore, test, reopen.
6. **Soak** 7 days, then reset brassberry-24 into a worker and clean up.

Rollback points:

- **Until the workers are reset:** start k0s again everywhere. Nothing has changed.
- **Until the entry point is reopened:** restore the k8s-worker-1 snapshot, rename nothing back (the snapshot predates the renames), rejoin the Pis to the old control plane with fresh worker tokens, start k0s on brassberry-24.
- **After reopening:** forward only.

## Open Questions

- Is `192.168.1.60` outside the Freebox DHCP range? To check on the box before the VM is created.
- Where the 79 released `nfs-client` directories on brassberry-25 go: archive to `tank`, or delete after review. Not part of the window.

Settled with the owner on 2026-12-26: "NAS" means jonbonas, an API outage during a jonbonas outage is acceptable, a window of several hours is fine, a worker outside the LAN must stay possible, `local-path` moves to `Retain`, and the Prometheus history is kept if that is cheap and dropped otherwise.
