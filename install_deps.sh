#!/usr/bin/env bash
set -euo pipefail

# install_deps.sh - Multi-distro installer for CityLab Phase1 PoC
# Supports: Nobara/Fedora, Ubuntu/Debian, Arch/Manjaro/CachyOS (partial AUR helper)
# Runs package manager operations and installs system-wide Python packages so
# Mininet processes (run under sudo) can import required modules.

if [[ -f /etc/os-release ]]; then
  . /etc/os-release
  id=${ID,,}
  ids="$id ${ID_LIKE:-}"
  ids=${ids,,}
else
  echo "Cannot detect distro (no /etc/os-release). Install mininet and openvswitch manually." >&2
  exit 1
fi

echo "Detected distro: $NAME (ID=$id)"

install_pip_pkgs() {
  echo "[+] Installing Python packages system-wide (pymodbus, pyserial, python-dotenv, scapy, helics, impacket)"
  # PEP 668: Arch/CachyOS marcan el Python del sistema como externally-managed
  export PIP_BREAK_SYSTEM_PACKAGES=1
  python3 -m pip install --upgrade pip || true
  # pymodbus pinned to 2.5.3; its sync client needs pyserial. v3.x breaks the sync server API.
  python3 -m pip install pymodbus==2.5.3 pyserial python-dotenv==1.1.0 scapy==2.6.1 helics==3.4.0 impacket paramiko requests || true
}

if [[ $ids =~ (fedora|nobara|rhel) ]]; then
  echo "[+] Using dnf for Fedora/Nobara/RHEL"
  dnf install -y epel-release || true
  dnf install -y git python3-pip python3-tkinter openvswitch mininet nmap hydra wireshark-cli tmux nano vim openssh-server sshpass || {
    echo "dnf install failed; attempting Mininet install from source"
    git clone https://github.com/mininet/mininet.git /tmp/mininet
    /tmp/mininet/util/install.sh -a
  }
  systemctl enable --now openvswitch || true
  install_pip_pkgs
  echo "[+] Done. Verify with: sudo ovs-vsctl show"

elif [[ $ids =~ (ubuntu|debian|linuxmint) ]]; then
  echo "[+] Using apt for Debian/Ubuntu/Mint"
  apt update
  apt install -y git python3-pip python3-tk mininet openvswitch-switch nmap hydra tshark tmux nano vim openssh-server sshpass || {
    echo "apt install failed for mininet/openvswitch; please install manually" >&2
  }
  systemctl enable --now openvswitch || true
  install_pip_pkgs
  echo "[+] Done. Verify with: sudo ovs-vsctl show"

elif [[ $ids =~ (arch|manjaro|cachyos) ]]; then
  echo "[+] Using pacman for Arch/Manjaro"
  pacman -Syu --needed --noconfirm base-devel git python-pip tk openvswitch nmap hydra wireshark-cli tmux nano vim openssh sshpass || true
  # Try to install mininet via AUR helper if present
  # makepkg rechaza root: el helper AUR corre como el usuario que invocó sudo
  aur_user="${SUDO_USER:-}"
  if [[ -n $aur_user && $aur_user != root ]] && command -v yay >/dev/null 2>&1; then
    sudo -u "$aur_user" yay -S --needed --noconfirm mininet || true
  elif [[ -n $aur_user && $aur_user != root ]] && command -v paru >/dev/null 2>&1; then
    sudo -u "$aur_user" paru -S --needed --noconfirm mininet || true
  else
    echo "Sin helper AUR utilizable. Instala mininet como tu usuario (no root):
  git clone https://github.com/mininet/mininet.git /tmp/mininet && /tmp/mininet/util/install.sh -a" >&2
  fi
  # Arch/CachyOS no tienen unit "openvswitch": ovs-vswitchd arrastra a ovsdb-server
  systemctl enable --now ovs-vswitchd || true
  install_pip_pkgs
  echo "[+] Done. Verify with: sudo ovs-vsctl show"

else
  echo "Unsupported distro: $id. Please install mininet and openvswitch manually." >&2
  exit 1
fi

cat <<'EOF'

Installation finished.
Next steps:
  1) Verify Open vSwitch: sudo ovs-vsctl show
  2) Run the topology tests: sudo python3 network/topology.py --test
  3) Start Mininet interactively: sudo python3 network/topology.py

If Python packages fail to be importable under sudo, run:
  sudo python3 -m pip install pymodbus==2.5.3 pyserial python-dotenv==1.1.0 scapy==2.6.1 helics==3.4.0
or use the script again as root.

EOF
