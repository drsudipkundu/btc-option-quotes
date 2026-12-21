#!/bin/bash
# Daily copy of the finished Binance+Delta book hours to Google Drive (delta_bot_server/bnbook). Then removes from the
# server only this recorder's own .gz files older than 14 days, and only after Drive is checked to hold every one of them.
H=$HOME/deltabot; S=$H/bnbook; D=gdrive:delta_bot_server/bnbook; LOG=$H/logs/bnbook_sync.log
[ -d "$S" ] || exit 0
if rclone copy "$S" "$D" --include "*.gz" --transfers 2 >>$LOG 2>&1 && rclone check "$S" "$D" --include "*.gz" --one-way >>$LOG 2>&1; then
  find "$S" -maxdepth 1 -name '*.gz' -mtime +14 -delete
  echo "$(date '+%F %T') OK, $(du -sh $S | cut -f1) on server" >>$LOG
else
  echo "$(date '+%F %T') FAILED - nothing deleted" >>$LOG; exit 1
fi
