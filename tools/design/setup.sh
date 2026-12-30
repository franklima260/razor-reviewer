#!/bin/bash
# Installs everything the tools need. Safe to run again. Then: source <this folder>/venv/bin/activate
set -e
cd "$(dirname "$0")"
if command -v apt-get >/dev/null && { ! ldconfig -p | grep -q libGLU.so.1 || ! ldconfig -p | grep -q libEGL.so.1 || [ ! -f /usr/share/fonts/truetype/dejavu/DejaVuSans.ttf ]; }; then
  S=""; [ "$(id -u)" = 0 ] || S=sudo
  $S apt-get update -qq; $S apt-get install -y -qq libegl1 libgl1 libglu1-mesa libosmesa6 libxrender1 libxcursor1 libxft2 libxinerama1 fonts-dejavu-core >/dev/null
fi
command -v uv >/dev/null || python3 -m pip install -q uv
[ -d venv ] || uv venv -q --python 3.13 venv
VIRTUAL_ENV=$PWD/venv uv pip install -q -r requirements.txt
if [ ! -f venv/three/build/three.min.js ]; then                    # the 3D library the page carries inside it (MIT license)
  mkdir -p venv/three; curl -fsSL https://registry.npmjs.org/three/-/three-0.128.0.tgz | tar xz -C venv/three --strip-components=1 package/build/three.min.js package/examples/js/controls/OrbitControls.js package/LICENSE
fi
echo "ready: source $PWD/venv/bin/activate"
