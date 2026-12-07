#!/bin/bash
# 7-Dec-2026: read-only - print the night lines of the Deribit job already run (logs/deribit_nights.txt). Changes nothing.
cd ~/deltabot
grep -c '^N,' logs/deribit_nights.txt
grep '^N,' logs/deribit_nights.txt | cut -d, -f2-9
