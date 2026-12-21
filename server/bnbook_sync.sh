#!/bin/bash
# Daily copy of the finished hours of two recorders (bnbook = Binance+Delta book, crashbook = Delta options in a fast market) to
# Google Drive (delta_bot_server/<name>). Then removes from the server only these recorders' own .gz files older than 14 days,
# and only after Drive is checked to hold every one of them.
H=$HOME/deltabot; LOG=$H/logs/bnbook_sync.log; RC=0
for N in bnbook crashbook; do
  S=$H/$N; D=gdrive:delta_bot_server/$N
  [ -d "$S" ] || continue
  [ -f "$S/events.csv" ] && rclone copy "$S/events.csv" "$D" >>$LOG 2>&1
  if rclone copy "$S" "$D" --include "*.gz" --transfers 2 >>$LOG 2>&1 && rclone check "$S" "$D" --include "*.gz" --one-way >>$LOG 2>&1; then
    find "$S" -maxdepth 1 -name '*.gz' -mtime +14 -delete
    echo "$(date '+%F %T') $N OK, $(du -sh $S | cut -f1) on server" >>$LOG
  else
    echo "$(date '+%F %T') $N FAILED - nothing deleted" >>$LOG; RC=1
  fi
done
exit $RC
