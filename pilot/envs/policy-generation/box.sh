#!/bin/bash
# box.sh NAME COPY SCRIPT ARGS...  Runs one generation step in the analyzer container:
# no network, 13 GB of memory, no swap. Records kernel memory counters 0.3 seconds.
name=$1 copy=$2; shift 2
log=~/w/run/$name; mkdir -p $log
docker run -d --name $name --network none --memory 13g --memory-swap 13g --tmpfs /results \
  -v $copy:/pickleball -v ~/w/fork:/original:ro -v ~/w/dev/pilot:/pilot -v ~/w/run:/run-scripts:ro \
  -w /pilot pickleball-generate-exp2 "$@" > $log/id
id=$(cat $log/id); start=$(date +%s)
cg=$(find /sys/fs/cgroup/memory -type d -name "$id" | head -1); rss=0; peak=0; hits=0
while [ "$(docker inspect -f '{{.State.Running}}' $id)" = true ]; do
  a=$(awk '$1=="total_rss"{print $2}' $cg/memory.stat 2>/dev/null); [ "${a:-0}" -gt $rss ] && rss=$a
  a=$(cat $cg/memory.max_usage_in_bytes 2>/dev/null); [ "${a:-0}" -gt $peak ] && peak=$a
  a=$(cat $cg/memory.failcnt 2>/dev/null); hits=${a:-$hits}
  sleep 0.3
done
docker logs $id > $log/output.txt 2>&1
printf '{"container":"%s","seconds":%s,"exit_code":%s,"oom_killed":%s,"peak_bytes_with_file_cache":%s,"peak_bytes_program_memory":%s,"times_limit_reached":%s}\n' \
  $name $(( $(date +%s)-start )) "$(docker inspect -f '{{.State.ExitCode}}' $id)" "$(docker inspect -f '{{.State.OOMKilled}}' $id)" $peak $rss $hits | tee $log/machine.json
docker rm $id >/dev/null
