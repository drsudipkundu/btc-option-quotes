#!/bin/bash
# 13-Dec-2026: READ-ONLY - did the maintenance watcher run and send its Telegram message? Changes NOTHING.
cd ~/deltabot
echo "== last lines of logs/maintwatch.log"; tail -n 8 logs/maintwatch.log 2>&1 | cut -c1-200
echo "== state/maint.json (told / status)"; ./venv/bin/python -c "import json;d=json.load(open('state/maint.json'));print('told',d.get('told'),'status',d.get('status'),'fails',d.get('fails'),'mine',d.get('mine'))"
echo "== cron"; crontab -l | grep -- '-s46'
echo "MAINTCHK DONE (nothing changed)"
