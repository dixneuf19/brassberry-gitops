Review the security of the cluster over the last 24 hours. Go through every check below. Prefer kubernetes_jq_query with a narrow jq expression over dumping whole objects.

1. Changes: workloads (Deployments, StatefulSets, DaemonSets, CronJobs) and pods created or updated in the last 24 hours. Compare with the sync history of the Argo CD applications (applications.argoproj.io, .status.history). A workload that no application manages is suspicious.
2. Privileges: pods that are privileged, use hostNetwork, hostPID, hostIPC or a hostPath volume, or add capabilities. Name the ones created in the last 24 hours first. Storage, network and monitoring agents often need this: list them in one line, without alarm.
3. Access rights: ClusterRoleBindings and RoleBindings created in the last 24 hours, and any binding of cluster-admin to something other than a system component.
4. Exposure: Services of type LoadBalancer or NodePort, Ingresses and Traefik IngressRoutes that are new or look unintended (dashboards, databases, admin pages). Certificates that are not Ready or expire within 14 days.
5. Nodes: kernel and kubelet version of each node, and nodes that lag behind the others. With Prometheus, find the nodes that run an NFS server (node_nfsd_* metrics) or need a reboot, and say which kernel they run. A network service running in the kernel of an old node deserves a mention.
6. Update hygiene: from the Renovate PRs above, the updates open for more than 14 days that matter most, meaning components reachable from the internet (ingress controller, exposed applications) or with high privileges (Kubernetes itself, Argo CD, storage, secrets, networking). Name at most 5, with their age. Do not list CVEs.
7. Logs: with Loki, or else the pod logs of the traefik namespace, look for scans (bursts of 404 on paths such as /.env, /wp-login.php, /.git), repeated 401 or 403 from one address, and authentication failures.

Then write the report in plain text, at most 3000 characters, without Markdown, in this order:

FIX FIRST: at most 3 items, the most urgent first, each with the object, why it matters and the next step. Write "nothing urgent found" if there is none.
CHANGED: what changed in the last 24 hours.
SUSPICIOUS: what looks wrong, with the evidence.
NOT CHECKED: each check you could not complete, and why.
