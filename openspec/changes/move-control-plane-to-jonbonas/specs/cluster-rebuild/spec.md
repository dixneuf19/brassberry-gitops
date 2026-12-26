## ADDED Requirements

### Requirement: The cluster can be rebuilt from git, Bitwarden and backups
A new cluster SHALL be brought to the state of the old one from this repository, Bitwarden Secrets Manager, the data on the nodes and jonbonas, and the offsite database backups, with no backup of etcd, following a written bootstrap runbook. The only secret typed by hand SHALL be the Bitwarden machine account token.

#### Scenario: Bootstrap
- **WHEN** the runbook is followed on a cluster with no workload
- **THEN** Argo CD ends with every application `Synced` and `Healthy` without any manual `kubectl apply` beyond the runbook's steps

#### Scenario: State that lived only in etcd
- **WHEN** the pre-cutover audit lists Secrets and ConfigMaps not owned by Argo CD, External Secrets, cert-manager or Helm
- **THEN** each one has a source in git or Bitwarden, or a step in the runbook

### Requirement: Dynamically provisioned volumes are found by name
Every StorageClass in use SHALL place a volume in a directory derived from the PVC namespace and name only, so that a PVC recreated with the same name on the same node or NFS export gets the same data.

#### Scenario: local-path after a rebuild
- **WHEN** a chart creates a `local-path` PVC whose `<namespace>/<pvc>` directory already exists on the selected node
- **THEN** the pod mounts that directory with its existing content

#### Scenario: nfs-jonbonas after a rebuild
- **WHEN** a chart creates an `nfs-jonbonas` PVC whose directory already exists under `tank/data`
- **THEN** the pod mounts that directory with its existing content

#### Scenario: First provisioning
- **WHEN** the directory does not exist
- **THEN** the provisioner creates it empty

### Requirement: Deleting a claim never deletes data
Every StorageClass in use SHALL have the `Retain` reclaim policy.

#### Scenario: A PVC is deleted
- **WHEN** a PVC is deleted, by hand or by an Argo CD prune
- **THEN** its directory and content stay on the node or the NFS export, and the PV becomes `Released`

#### Scenario: The PVC comes back
- **WHEN** a PVC with the same namespace and name is created again
- **THEN** it is bound to a new PV on the same directory

### Requirement: Postgres clusters are restored from their object store
Each CNPG cluster SHALL be recoverable into a new Kubernetes cluster from its barman object store, and SHALL archive under a `serverName` different from the one it was recovered from.

#### Scenario: Recovery
- **WHEN** a `Cluster` with `bootstrap.recovery` is created in the new cluster
- **THEN** it reaches a healthy state and the row counts of every user table match those recorded after the final backup

#### Scenario: Archiving after recovery
- **WHEN** the recovered cluster takes its first scheduled backup
- **THEN** the backup completes under the new `serverName` and the old archive is unchanged

### Requirement: Certificates survive a rebuild without mass re-issuance
TLS Secrets and the ACME account key SHALL be restored before the `Certificate` objects are created.

#### Scenario: Cutover
- **WHEN** the apps chart is applied after the Secrets were restored
- **THEN** cert-manager creates no ACME order for a certificate whose Secret is present and valid

### Requirement: The old control plane is kept until the new one has soaked
The etcd data and configuration of the previous controller SHALL stay on its disk, with k0s stopped, for 7 days after the cutover.

#### Scenario: Rollback inside the window
- **WHEN** the go or no-go check fails before the entry point is reopened
- **THEN** restoring the k8s-worker-1 snapshot and starting the old control plane brings back the previous cluster with the data as of the snapshot
