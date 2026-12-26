Every stage ends with a **Test** and names its **Rollback**. Cluster commands use `--context` and a request timeout. Nothing here is applied by merging this change.

## 1. Stabilize brassberry-24 now (independent of the rest)

- [ ] 1.1 Run `k0s backup` on brassberry-24 at a quiet hour and copy the archive off the node, encrypted. It holds the CA keys and every Secret
- [ ] 1.2 Enable zram swap on brassberry-24 (Ansible), sized at half of memory
- [ ] 1.3 List what still runs on brassberry-24 besides the control plane and move or drop what is not required there
- [ ] 1.4 Land #2073 (memory requests and system reservation)
- [ ] 1.5 Add alerts on memory and IO pressure (PSI) and on API server etcd request latency for the controller, and scrape the etcd disk metrics (`--enable-metrics-scraper`)
- [ ] 1.6 Enable client-side netmap caching in the tailnet policy if the clients are recent enough, so a rebooted node does not need the coordination server
- **Test:** 7 days with 5 min load under 8 on brassberry-24 and no API server restart. The backup archive lists a non-empty etcd snapshot
- **Rollback:** each item reverts on its own (disable zram, revert the PR)

## 2. Prepare (no downtime)

- [ ] 2.1 Land #1838 and run the restore drill for immich, playground and spliit. Record durations
- [ ] 2.2 Land #2034 (LAN addressing) and #1819 (tailnet tags). Keep #1967 (Prometheus on k8s-worker-1) for the window, where it costs no extra downtime
- [ ] 2.3 Audit etcd-only state: Secrets and ConfigMaps not owned by Argo CD, External Secrets, cert-manager or Helm. Move each one to Bitwarden or to git, or write down how it is recreated
- [ ] 2.4 Check that no chart pins a pod to brassberry-24 or tolerates the master taint on purpose
- [ ] 2.5 Write the bootstrap runbook from the README steps (Bitwarden token secret, Argo CD chart, apps chart) as one ordered list with expected timings
- [ ] 2.6 Write the helper (Python) that reads the live PVs and prints the `local-path` rename map: node, old directory, new `<namespace>/<pvc>` directory, size
- [ ] 2.7 Prepare, without merging, the cutover PR: `cluster/k0sctl.yaml` for the new cluster, `local-path-provisioner` at v0.0.27 or later with `pathPattern` and `reclaimPolicy: Retain`, the Prometheus node selector from #1967, the three CNPG manifests with `bootstrap.recovery`, `externalClusters` and a new `serverName`
- [ ] 2.8 Check on the Freebox that `192.168.1.60` is outside the DHCP range
- **Test:** three successful CNPG drills with matching row counts. The audit list is empty or every line has an owner. `helm template` renders the cutover PR
- **Rollback:** nothing to roll back

## 3. Build k8s-cp-1 (no downtime)

- [ ] 3.1 `terraform/proxmox`: VM 220 at `192.168.1.60` (2 vCPU, 6 GiB, 40 GiB on `fastpool`, start on boot), applied by hand
- [ ] 3.2 Ansible: inventory group for controllers, baseline playbooks, tailscaled ordered after the network, journal cap
- [ ] 3.3 `terraform/cloud`: tailnet tag and key expiry disabled for the node
- [ ] 3.4 Ansible: `k8s-api.home.arpa` in `/etc/hosts` on every node and on `k8s-cp-1`
- [ ] 3.5 Measure fdatasync latency on the VM disk with `fio` (the etcd docs example), on the VM only
- **Test:** p99 fdatasync under 10 ms. The VM survives a reboot of jonbonas and comes back by itself. Every node resolves the API name
- **Rollback:** `terraform destroy -target` of the VM, to be run by the owner. Remove the hosts entries

## 4. Rehearse (no downtime)

- [ ] 4.1 Create a throwaway 2 GiB worker VM on jonbonas
- [ ] 4.2 `k0sctl apply` a rehearsal config: `k8s-cp-1` as controller, the throwaway VM as worker, `externalAddress` set to the API name
- [ ] 4.3 Run the bootstrap runbook with a reduced apps list: Argo CD, External Secrets and the Bitwarden store, cert-manager with a staging issuer, `local-path-provisioner` with `pathPattern`, the CNPG operator. No MetalLB, no Traefik, no app that mounts live NFS directories
- [ ] 4.4 Check that konnectivity works with the name (`kubectl logs` and `kubectl exec` on the worker)
- [ ] 4.5 Create a `local-path` PVC, write a file, delete the PVC: the directory and the file are still on the node (`Retain`). Recreate the PVC with the same name: the pod sees the file
- [ ] 4.6 Recover spliit from the object store into the rehearsal cluster with the drill tool, with no WAL archiving
- [ ] 4.7 Back up `k8s-cp-1` with `vzdump` to `tank-backups` while k0s runs, change something in the cluster, restore the VM from the copy: the API comes back as of the copy and the worker reconnects without being touched
- [ ] 4.8 Reset both VMs and delete the throwaway worker (owner). Time every step
- **Test:** each of 4.4 to 4.7 passes. The runbook has measured timings and the window length is known
- **Rollback:** reset the two VMs. The live cluster was never involved

## 5. Cutover window (all apps down)

Before starting: the backup from 1.1 is refreshed, the tests of stages 2 to 4 are green, the cutover PR is reviewed.

- [ ] 5.1 Announce the window. Suspend Argo CD auto-sync by scaling the application controller to zero
- [ ] 5.2 Scale down the apps that write to databases, then take an on-demand CNPG backup of the three clusters and confirm the last WAL segment is archived
- [ ] 5.3 Export the TLS Secrets and the ACME account key, encrypted, outside git
- [ ] 5.4 Print and review the rename map from 2.6
- [ ] 5.5 Drain every worker, then `k0s stop` on the four workers and on brassberry-24. Run a last `k0s backup` on brassberry-24 just before stopping it
- [ ] 5.6 Snapshot the k8s-worker-1 VM in Proxmox
- **Checkpoint A.** Rollback so far: `k0s start` everywhere, scale Argo CD back
- [ ] 5.7 On each worker, check that nothing is mounted under `/var/lib/k0s`, then `k0s reset`. brassberry-24 is **not** reset
- [ ] 5.8 On k8s-worker-1, rename the plain `local-path` directories according to the map. Leave the three CNPG directories as they are. If time allows, copy the Prometheus TSDB from brassberry-27 into `monitoring/<pvc>` on k8s-worker-1 (about 19 GB), otherwise Prometheus starts empty
- [ ] 5.9 Merge the cutover PR. `k0sctl apply`: `k8s-cp-1` as controller, brassberry-25, 26, 27 and k8s-worker-1 as workers
- [ ] 5.10 Run the bootstrap runbook up to External Secrets and cert-manager. Restore the TLS Secrets and the ACME key before the apps chart creates the `Certificate` objects
- [ ] 5.11 Apply the apps chart. Watch the storage provisioners, MetalLB, Traefik and the CNPG operator first, then the three recoveries, then the rest
- [ ] 5.12 Run the checks below with the entry point still closed to the outside where possible
- **Checkpoint B, go or no-go.** Rollback: stop k0s on the new cluster, restore the k8s-worker-1 snapshot, start k0s on brassberry-24, rejoin the three Pis with fresh worker tokens from brassberry-24, revert the cutover PR
- [ ] 5.13 Reissue kubeconfigs (devbox, laptop, anything else holding the old CA) and reopen
- **Test:**
  - The 4 workers are `Ready`, every Argo CD app `Synced` and `Healthy`
  - Every PVC `Bound`, and each renamed directory is the one mounted (compare sizes with the map)
  - Row counts of the three databases match the counts taken at 5.2
  - WAL archiving works under the new `serverName` (one successful scheduled backup)
  - No new ACME order was created, or only for certificates that were missing
  - One public URL per app answers through oracle-arm
  - A photo uploaded to immich before the window is visible, a karakeep bookmark opens, navidrome plays a track
  - Stopping tailscaled on a worker for a minute does not make it `NotReady`

## 6. Soak and finish

- [ ] 6.1 Add the daily Proxmox backup job of `k8s-cp-1` to `tank-backups`, keeping a few copies, with an alert when the newest is older than 2 days
- [ ] 6.2 After 7 days: `k0s reset` on brassberry-24 (after the mount check), add it to `cluster/k0sctl.yaml` as a worker, `k0sctl apply`
- [ ] 6.3 Move brassberry-24 to the workers group in the inventory. Check the oracle-arm upstream list still matches the nodes
- [ ] 6.4 Delete the k8s-worker-1 snapshot, the three old PGDATA directories, the old Prometheus directory on brassberry-27 and the `k0s backup` archive of brassberry-24 (owner)
- [ ] 6.5 Restore the latest VM copy to a scratch VM ID with the network unplugged, check etcd starts, delete it. Log it next to the CNPG drills
- [ ] 6.6 Update `CLAUDE.md`, `README.md` and the backup docs (#1749): topology, bootstrap runbook, rebuild procedure
- [ ] 6.7 Land the k0s upgrades (#2027, then #1917)
- **Test:** brassberry-24 is `Ready` with no master taint and runs pods. A VM copy younger than a day is on `tank` and the drill restored it. A reboot of `k8s-cp-1` leaves every pod running and the API is back within 2 minutes
- **Rollback:** before 6.2, checkpoint B still applies in principle but loses a week of writes, so it is for a disaster only. After 6.2 the old control plane is gone and recovery goes through the VM copy or a rebuild
