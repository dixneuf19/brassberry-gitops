Review the security of the cluster over the last WINDOW_HOURS hours. Go through every check below. Prefer kubernetes_jq_query with a narrow jq expression over dumping whole objects.

1. Changes: workloads (Deployments, StatefulSets, DaemonSets, CronJobs) and pods created or updated in the last WINDOW_HOURS hours. Compare with the sync history of the Argo CD applications (applications.argoproj.io, .status.history). A workload that no application manages is suspicious.
2. Privileges: pods that are privileged, use hostNetwork, hostPID, hostIPC or a hostPath volume, or add capabilities. Name the ones created in the last WINDOW_HOURS hours first. Storage, network and monitoring agents often need this: list them in one line, without alarm.
3. Access rights: ClusterRoleBindings and RoleBindings created in the last WINDOW_HOURS hours, and any binding of cluster-admin to something other than a system component.
4. Exposure: Services of type LoadBalancer or NodePort, Ingresses and Traefik IngressRoutes that are new or look unintended (dashboards, databases, admin pages). Certificates that are not Ready or expire within 14 days.
5. Nodes: nodes that are not Ready, need a reboot (node_reboot_required) or run another kubelet version than the others. The kernel list above was compared with the packages of Ubuntu: put the OUTDATED nodes in FIX FIRST, as one item, with both versions. Draw no other conclusion from kernel versions, the numbers of raspi, generic and pve kernels are unrelated.
6. Logs: the access log counts above cover the whole period (top 15 of each), do not count again. Use Loki to look into what stands out there, and for authentication failures in the other namespaces. Loki rules: write regular expressions between backticks, select all namespaces with {namespace=~".+"}, and do not use topk or count_over_time over a long period. Leave the end time empty to search until now. Skip the namespace holmes: it holds your own past reports.

Facts about this cluster, so that you do not report them:

- RequestHost and RequestAddr are the site that was asked, on this cluster. When they are an IP address, it is the public address of this cluster, never the attacker.
- ClientHost is an address inside the cluster, not the visitor. The source of a request is unknown.
- Scans of public sites that got 400, 401, 403 or 404 are normal background noise: one line with the total is enough.
- A site that answers 200 with the same size for every path is a web app that serves its home page. It is not a finding. Compare DownstreamContentSize between paths first.
- The echo and whoami sites are test apps that answer 200 to everything with the content of the request.
- Images under ghcr.io/dixneuf19 are built by the owner from public repositories, their origin is known.
- The /api/webhook Ingresses of Burrito and Argo CD have no basic auth on purpose: a webhook secret authenticates them.

Then write the report for a phone screen, for a reader with little time: plain words, short sentences, at most 1500 characters in total. Leave out everything that is normal or expected. Use exactly this layout, without Markdown:

FIX FIRST
1. The problem in at most 8 words
Why: one short sentence with the evidence
Do: one short sentence with the next step

CHANGED
- one short line per change, at most 4 lines, similar changes grouped

SUSPICIOUS
- one short line each, at most 3 lines

NOT CHECKED
- one short line each, at most 3 lines

FIX FIRST has at most 3 items, the most urgent first. Only put a problem there if you verified it. When a section has no item, write only the line "- nothing" in it.
