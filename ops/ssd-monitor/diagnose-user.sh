#!/bin/bash
dir=/home/user/media-center-ui/ops/ssd-monitor
sudo /bin/bash "$dir/diagnose.sh" >"$dir/diagnostic.log" 2>&1
cat "$dir/diagnostic.log"
