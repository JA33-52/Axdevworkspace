#!/usr/bin/env bash
# À lancer sur l'HÔTE Proxmox (shell du node), en root.
# Crée un conteneur LXC, y installe l'agenda + to-do et le démarre tout seul.
#
# Usage :  bash -c "$(curl -fsSL https://raw.githubusercontent.com/TON_PSEUDO/TON_DEPOT/main/proxmox-install.sh)"
# Options (variables d'environnement) : PW=motdepasse  CTID=120  STORAGE=local-lvm  BRIDGE=vmbr0
set -euo pipefail

REPO="${REPO:-TON_PSEUDO/TON_DEPOT}"      # <- à remplacer par ton dépôt GitHub
BRANCH="${BRANCH:-main}"
STORAGE="${STORAGE:-local-lvm}"           # stockage du disque du conteneur
TPL_STORAGE="${TPL_STORAGE:-local}"       # stockage des templates
BRIDGE="${BRIDGE:-vmbr0}"
PW="${PW:-}"
CTID="${CTID:-$(pvesh get /cluster/nextid)}"

command -v pct >/dev/null || { echo "Ce script doit être lancé sur l'hôte Proxmox."; exit 1; }

echo "==> Template Debian"
pveam update >/dev/null
TPL="$(pveam available --section system | awk '/debian-12-standard/ {print $2}' | sort -V | tail -1)"
pveam list "$TPL_STORAGE" | grep -q "$TPL" || pveam download "$TPL_STORAGE" "$TPL"

echo "==> Création du conteneur $CTID"
pct create "$CTID" "$TPL_STORAGE:vztmpl/$TPL" \
  --hostname agenda --cores 1 --memory 512 --swap 256 \
  --rootfs "$STORAGE:4" --unprivileged 1 --onboot 1 \
  --net0 "name=eth0,bridge=$BRIDGE,ip=dhcp"
pct start "$CTID"

echo "==> Attente du réseau"
for i in $(seq 1 30); do
  pct exec "$CTID" -- getent hosts deb.debian.org >/dev/null 2>&1 && break
  sleep 2
done

echo "==> Installation de l'appli"
pct exec "$CTID" -- bash -c "
  set -e
  apt-get update -qq && apt-get install -y -qq python3 curl
  mkdir -p /opt/agenda
  curl -fsSL https://raw.githubusercontent.com/$REPO/$BRANCH/app.py -o /opt/agenda/app.py
  cat > /etc/systemd/system/agenda.service <<UNIT
[Unit]
Description=Agenda et To-do
After=network.target
[Service]
Environment=AGENDA_PASSWORD=$PW
Environment=PORT=8080
ExecStart=/usr/bin/python3 /opt/agenda/app.py
WorkingDirectory=/opt/agenda
Restart=always
[Install]
WantedBy=multi-user.target
UNIT
  systemctl daemon-reload && systemctl enable --now agenda
"

IP="$(pct exec "$CTID" -- hostname -I | awk '{print $1}')"
echo
echo "Terminé -> http://$IP:8080"
