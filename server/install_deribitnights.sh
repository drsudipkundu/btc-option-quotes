#!/bin/bash
# 7-Dec-2026: ONE-OFF data job. Rebuilds Deribit night ATM straddles 1 Oct..yesterday from public trade history (no account, no orders,
# nothing installed permanently, no bot restarted). Output is in this result mail.
set -e
cd ~/deltabot
curl -fsSL https://raw.githubusercontent.com/drsudipkundu/btc-option-quotes/${1:-main}/server/deribit_nights.py -o deribit_nights.py
timeout 1500 ./venv/bin/python deribit_nights.py 2026-10-01 | tee logs/deribit_nights.txt
echo "nightlive: $(systemctl is-active nightlive)"
