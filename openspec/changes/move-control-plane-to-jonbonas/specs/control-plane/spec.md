## ADDED Requirements

### Requirement: The control plane runs on a dedicated VM
The k0s control plane SHALL run on `k8s-cp-1`, a VM on jonbonas created by `terraform/proxmox`, with the `controller` role and no kubelet. No Raspberry Pi SHALL run a controller.

#### Scenario: A DaemonSet is added
- **WHEN** a new DaemonSet is synced by Argo CD
- **THEN** no pod of it is scheduled on `k8s-cp-1`, which is not a Kubernetes node

#### Scenario: A worker thrashes
- **WHEN** a Raspberry Pi worker runs out of memory and stops responding
- **THEN** the API server keeps answering and Argo CD can sync a fix

#### Scenario: jonbonas reboots
- **WHEN** jonbonas restarts
- **THEN** `k8s-cp-1` starts by itself and the API answers within 2 minutes of the VM booting

### Requirement: Nodes reach the API by a stable name over the LAN
Workers SHALL reach the API server through the name set in `spec.api.externalAddress`, resolved on each node to a LAN address managed by Ansible. The API server SHALL start and serve the workers without Tailscale.

#### Scenario: Tailscale is down on the controller
- **WHEN** `k8s-cp-1` boots while tailscaled cannot log in
- **THEN** the API server starts and every worker stays `Ready`

#### Scenario: Tailscale is down on a worker
- **WHEN** tailscaled is stopped on a worker
- **THEN** the worker stays `Ready`

#### Scenario: The control plane moves
- **WHEN** the API name is pointed at another address serving the same cluster CA
- **THEN** workers reconnect without a reset or a new join token

### Requirement: Admins reach the API over Tailscale
The API server certificate SHALL include the Tailscale name of `k8s-cp-1`, and admin kubeconfigs SHALL use it.

#### Scenario: kubectl from devbox
- **WHEN** `kubectl --context brassberry-k0s get nodes` runs on devbox
- **THEN** it connects over the tailnet and the certificate is valid for the name used

### Requirement: The control plane is backed up offsite
`k8s-cp-1` SHALL run `k0s backup` daily, encrypt the archive before it leaves the VM, and upload it to object storage. An alert SHALL fire when the newest archive is older than 2 days.

#### Scenario: Daily backup
- **WHEN** the timer fires
- **THEN** a new encrypted archive appears in the bucket and no unencrypted copy remains outside the VM

#### Scenario: The VM is lost
- **WHEN** `k8s-cp-1` is recreated with the same address and name and the latest archive is restored on it
- **THEN** the workers reconnect untouched and every object is back as of the archive time

#### Scenario: Restore drill
- **WHEN** the drill restores the latest archive on a scratch VM
- **THEN** the API server starts and lists the cluster's namespaces, and the drill is logged with its date and duration

### Requirement: brassberry-24 is a plain worker
After the soak period brassberry-24 SHALL be a worker with no control plane component and no master taint.

#### Scenario: After the soak
- **WHEN** brassberry-24 has been reset and joined
- **THEN** it is `Ready`, schedulable, and `k0s status` reports the worker role
