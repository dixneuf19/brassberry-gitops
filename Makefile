ANSIBLE_INVENTORY := ansible/hosts.yaml

all: ping kernel-modules journald mounts nfs-server

# Tailscale binary from PATH (works on macOS Homebrew, Linux, etc.)
TS_BINARY := $(shell which tailscale)

# tailscale-hostmap: source is upstream main; pull to update, review in git, then run locally
# Source: https://github.com/mxbi/tailscale-hostmap (branch: main)
TS_HOSTMAP_SOURCE := https://raw.githubusercontent.com/mxbi/tailscale-hostmap/refs/heads/main/tailscale-hostmap.py

TS_HOSTMAP_SCRIPT := ansible/scripts/tailscale-hostmap.py

tailscale-hostmap-pull:
	curl -sSL $(TS_HOSTMAP_SOURCE) | awk 'NR==1{print; print "# Source: https://github.com/mxbi/tailscale-hostmap (main)"; next} {print}' > $(TS_HOSTMAP_SCRIPT)

tailscale-hosts:
	@sudo uv run $(TS_HOSTMAP_SCRIPT) --ts-binary $(TS_BINARY) --include-shared

# --- Generic playbooks (ansible/playbooks/) ---
ping:
	ansible-playbook -i $(ANSIBLE_INVENTORY) ansible/playbooks/ping.yaml

reboot:
	ansible-playbook -i $(ANSIBLE_INVENTORY) ansible/playbooks/reboot.yaml

tailscale:
	ansible-playbook -i $(ANSIBLE_INVENTORY) ansible/playbooks/tailscale.yaml

# --- Raspberry Pi playbooks (ansible/playbooks/pi-*) ---
jellyfin:
	ansible-playbook -i $(ANSIBLE_INVENTORY) ansible/playbooks/pi-jellyfin.yaml

mounts:
	ansible-playbook -i $(ANSIBLE_INVENTORY) ansible/playbooks/pi-mounts.yaml

# --- Cluster lifecycle playbooks (ansible/playbooks/cluster-*) ---
kernel-modules:
	ansible-playbook -i $(ANSIBLE_INVENTORY) ansible/playbooks/cluster-kernel-modules.yaml

journald:
	ansible-playbook -i $(ANSIBLE_INVENTORY) ansible/playbooks/cluster-journald.yaml

upgrade:
	ansible-playbook -i $(ANSIBLE_INVENTORY) ansible/playbooks/cluster-upgrade.yaml

nfs-server:
	ansible-playbook -i $(ANSIBLE_INVENTORY) ansible/playbooks/cluster-nfs-server.yaml

remove-nfs-server:
	ansible-playbook -i $(ANSIBLE_INVENTORY) ansible/playbooks/cluster-remove-nfs-server.yaml

# --- Cluster (k0s) ---
kubeconfig:
	k0sctl kubeconfig --config cluster/k0sctl.yaml >> ${KUBECONFIG}

k0sctl:
	k0sctl apply --config cluster/k0sctl.yaml

# --- Proxmox ---
# Step 1: Run community post-install script (interactive, via SSH)
# Handles: repos, subscription nag, HA disable, update
# Source: https://community-scripts.github.io/ProxmoxVE/
proxmox-post-install:
	TERM=xterm-256color ssh -t root@192.168.1.30 "bash -c \"\$$(curl -fsSL https://raw.githubusercontent.com/community-scripts/ProxmoxVE/main/tools/pve/post-pve-install.sh)\""

# Step 2: Ansible bootstrap (uses local IP, Tailscale not yet set up)
# Handles: ZFS rpool tuning, packages, Tailscale, Terraform API token
# After this: run 'ssh root@192.168.1.30 tailscale up' then 'make tailscale-hosts'
proxmox-bootstrap:
	ansible-playbook -i $(ANSIBLE_INVENTORY) ansible/playbooks/proxmox-bootstrap.yaml -e "ansible_host=192.168.1.30"

# Step 3+: Use Tailscale address (run 'make tailscale-hosts' first after joining tailnet)
proxmox-zfs:
	ansible-playbook -i $(ANSIBLE_INVENTORY) ansible/playbooks/proxmox-zfs.yaml

# Force PCIe ASPM via GRUB (fixes broken ACPI FADT on CWWK N355)
proxmox-grub-aspm:
	ansible-playbook -i $(ANSIBLE_INVENTORY) ansible/playbooks/proxmox-grub-aspm.yaml

# NFS server on Proxmox (exports tank/media + tank/data)
proxmox-nfs:
	ansible-playbook -i $(ANSIBLE_INVENTORY) ansible/playbooks/proxmox-nfs.yaml

# node_exporter on the Proxmox host (CPU/NVMe/HDD temperatures)
proxmox-node-exporter:
	ansible-playbook -i $(ANSIBLE_INVENTORY) ansible/playbooks/proxmox-node-exporter.yaml

.PHONY: all ping reboot tailscale jellyfin mounts kernel-modules upgrade nfs-server remove-nfs-server kubeconfig k0sctl proxmox-post-install proxmox-bootstrap proxmox-zfs proxmox-grub-aspm proxmox-nfs proxmox-node-exporter tailscale-hostmap-pull tailscale-hosts
