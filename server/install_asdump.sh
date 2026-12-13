#!/bin/bash
# 13-Dec-2026: READ-ONLY - show the limit-setting parts of autosize.py (server copy differs from GitHub). Changes NOTHING.
cd ~/deltabot
echo "== autosize.py 40-60"; sed -n 40,60p autosize.py | sed 's/^/|/' | cut -c1-170
echo "== autosize.py 115-145"; sed -n 115,145p autosize.py | sed 's/^/|/' | cut -c1-170
echo "== where limits/cap30 are called"; grep -n -E "cap30\(|set_limits|new_limits|def limits_for|limits_for\(" autosize.py | cut -c1-150
echo "== maintwatch log start"; head -n 6 logs/maintwatch.log | cut -c1-200
echo "== Telegram test from the watcher path"; ./venv/bin/python -c "from nightwatch import tg_send; print(\"sent:\", tg_send(\"TEST from the maintenance watcher (stage 46): if you see this, its Telegram messages work. Tonight it pauses the 23:30 sale at 21:00 for the 01:00-02:00 Delta maintenance.\"))" 2>&1 | tail -n 3
echo "ASDUMP DONE (nothing changed)"
