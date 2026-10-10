#!/bin/bash
echo "Starting Run 2 at $(date)"
start2=$(date +%s)
DOCKER_DEFAULT_PLATFORM=linux/amd64 docker compose run --rm pickleball-generate python3 -u /pickleball/runtests.py 2>&1 | tee research/logs/phase3_run2.log
end2=$(date +%s)
echo "Run 2 finished. Wall-clock: $((end2-start2)) seconds" >> research/logs/phase3_run2_time.txt

echo "Starting Run 3 at $(date)"
start3=$(date +%s)
DOCKER_DEFAULT_PLATFORM=linux/amd64 docker compose run --rm pickleball-generate python3 -u /pickleball/runtests.py 2>&1 | tee research/logs/phase3_run3.log
end3=$(date +%s)
echo "Run 3 finished. Wall-clock: $((end3-start3)) seconds" >> research/logs/phase3_run3_time.txt
