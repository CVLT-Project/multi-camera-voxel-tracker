# OS packages of the Pi nodes, sourced by setup_pi.sh (installs) and fetch_packages.sh (downloads).
# The nodes have no internet (NF-VLT-28): setup_pi.sh installs only from deploy/packages/<role>/.
COMMON_PKGS=(python3-opencv python3-numpy python3-gpiozero python3-pip linuxptp)
CAMERA_ONLY_PKGS=(python3-picamera2)

# role_packages <camera|control>: the package names of that role, one per line.
role_packages() {
  printf '%s\n' "${COMMON_PKGS[@]}"
  if [[ "$1" == camera ]]; then printf '%s\n' "${CAMERA_ONLY_PKGS[@]}"; fi
}
