# OS packages of the Pi nodes, sourced by setup_pi.sh (installs) and fetch_packages.sh (downloads).
# setup_pi.sh installs them online with apt, or offline from deploy/packages/<role>/ if present.
# git: the nodes report the commit of their tree as software version (common/node_health.py).
# python3-setuptools: setup_pi.sh step 5 builds src/ with --no-build-isolation (pyproject.toml
# build-backend setuptools.build_meta), so it must come from the system; apt installs without
# recommends, which may not pull it in.
COMMON_PKGS=(python3-opencv python3-numpy python3-gpiozero python3-pip python3-setuptools linuxptp git)
CAMERA_ONLY_PKGS=(python3-picamera2)

# role_packages <camera|control>: the package names of that role, one per line.
role_packages() {
  printf '%s\n' "${COMMON_PKGS[@]}"
  if [[ "$1" == camera ]]; then printf '%s\n' "${CAMERA_ONLY_PKGS[@]}"; fi
}
