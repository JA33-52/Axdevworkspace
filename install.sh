#!/bin/bash
# À lancer en root DANS un conteneur LXC Debian/Ubuntu (ou une VM) : bash install.sh
set -e
read -rp "Mot de passe d'accès (vide = aucun) : " PW
apt-get update -qq && apt-get install -y -qq python3
mkdir -p /opt/agenda
cp "$(dirname "$0")/app.py" /opt/agenda/app.py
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
echo "OK -> http://$(hostname -I | awk '{print $1}'):8080"
