Review the security of the cluster over the last WINDOW_HOURS hours. Go through every check below. Prefer kubernetes_jq_query with a narrow jq expression over dumping whole objects.

1. Changes: workloads (Deployments, StatefulSets, DaemonSets, CronJobs) and pods created or updated in the last WINDOW_HOURS hours. Compare with the sync history of the Argo CD applications (applications.argoproj.io, .status.history). A workload that no application manages is suspicious.
2. Privileges: pods that are privileged, use hostNetwork, hostPID, hostIPC or a hostPath volume, or add capabilities. Name the ones created in the last WINDOW_HOURS hours first. Storage, network and monitoring agents often need this: list them in one line, without alarm.
3. Access rights: ClusterRoleBindings and RoleBindings created in the last WINDOW_HOURS hours, and any binding of cluster-admin to something other than a system component.
4. Exposure: Services of type LoadBalancer or NodePort, Ingresses and Traefik IngressRoutes that are new or look unintended (dashboards, databases, admin pages). Certificates that are not Ready or expire within 14 days.
5. Nodes: kernel and kubelet version of each node, and nodes that lag behind the others. List every NFS server with its kernel using this PromQL query, and mention each one that runs an older kernel than the others or than its peers: node_nfsd_server_threads * on(instance) group_left(nodename, release) node_uname_info
6. Logs: with Loki, look for scans, repeated 401 or 403, and authentication failures. Traefik access logs are JSON, for example:
   topk(15, sum by (RequestHost, DownstreamStatus) (count_over_time({namespace="traefik"} | json | DownstreamStatus=~"401|403|404" [WINDOW_HOURSh])))
   topk(15, sum by (RequestHost, RequestPath, DownstreamStatus) (count_over_time({namespace="traefik"} |~ "\\.env|\\.git|wp-login" | json [WINDOW_HOURSh])))
   Labels made by "| json" have underscores instead of hyphens: request_User_Agent. A query may not return more than 500 series, so group by few labels and use topk.

Facts about this cluster, so that you do not report them:

- RequestHost and RequestAddr are the site that was asked, on this cluster. When they are an IP address, it is the public address of this cluster, never the attacker.
- ClientHost is an address inside the cluster, not the visitor. The source of a request is unknown.
- Scans of public sites that got 400, 401, 403 or 404 are normal background noise: one line with the total is enough.
- A site that answers 200 with the same size for every path is a web app that serves its home page. It is not a finding. Compare DownstreamContentSize between paths first.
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

FIX FIRST has at most 3 items, the most urgent first. Only put a problem there if you verified it. Write "- nothing" in a section that is empty.
