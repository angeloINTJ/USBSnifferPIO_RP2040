#!/usr/bin/env bash
# Installs Wireshark + tshark and configures USB capture (usbmon) without needing to run the GUI as root.
set -euo pipefail

echo "=== 1. Installing Wireshark and tshark ==="
sudo apt-get update
sudo DEBIAN_FRONTEND=noninteractive apt-get install -y wireshark tshark

echo "=== 2. Enabling capture for users in the 'wireshark' group ==="
echo "wireshark-common wireshark-common/install-setuid boolean true" | sudo debconf-set-selections
sudo dpkg-reconfigure -f noninteractive wireshark-common
sudo usermod -aG wireshark "$USER"

echo "=== 3. Loading the usbmon module and creating a udev rule ==="
sudo modprobe usbmon

# Load usbmon automatically at boot
echo "usbmon" | sudo tee /etc/modules-load.d/usbmon.conf >/dev/null

# Allow read/write (O_RDWR is required by libpcap/usbmon) for the wireshark group
echo 'SUBSYSTEM=="usbmon", GROUP="wireshark", MODE="0660"' \
    | sudo tee /etc/udev/rules.d/99-usbmon.rules >/dev/null

sudo udevadm control --reload-rules
sudo udevadm trigger --subsystem-match=usbmon
sudo chgrp wireshark /dev/usbmon* 2>/dev/null || true
sudo chmod 660 /dev/usbmon* 2>/dev/null || true

echo ""
echo "=== Installation complete ==="
echo "Installed versions:"
wireshark --version | head -n 1
tshark --version | head -n 1
echo ""
echo "Available usbmon interfaces:"
ls -l /dev/usbmon*
echo ""
echo "IMPORTANT: To use wireshark/tshark without 'sudo' in this terminal, run:"
echo "  newgrp wireshark"
echo "(or log out and back in)."
