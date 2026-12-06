#!/bin/bash
# GCE startup script for the og-kaggle-replication spot VM (Debian 12). Installs Stockfish 15.1 (Debian apt, the
# same build OG's difficulty pass used) and a Python venv. The job itself (vm_run.sh, installed on the VM as /opt/og/code/run.sh) is copied in and started over
# SSH, because it needs the Kaggle token, which is only ever copied over SSH.
set -eux
export DEBIAN_FRONTEND=noninteractive
if [ ! -x /opt/og/venv/bin/python ]; then
  apt-get update
  apt-get install -y --no-install-recommends stockfish python3-venv unzip
  mkdir -p /opt/og
  python3 -m venv /opt/og/venv
  /opt/og/venv/bin/pip install --no-cache-dir chess numpy scipy scikit-learn pandas kaggle six
fi
/usr/games/stockfish <<< quit | head -1 > /opt/og/stockfish_version.txt || true
touch /opt/og/ready
