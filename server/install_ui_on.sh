#!/bin/bash
# start the chart/control page again (files were kept on the server and on Drive)
set -e
cd ~/deltabot
sudo systemctl enable --now ui
sleep 3
echo "ui: $(systemctl is-active ui)"; free -m | head -2
echo "UI ON DONE"
