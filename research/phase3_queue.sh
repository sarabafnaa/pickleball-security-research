#!/bin/bash
STATUS_FILE="research/logs/phase3_queue_status.txt"
LOG_DIR="research/logs"
echo "Starting queue at $(date)" > $STATUS_FILE

function log_status {
    echo "$1 - $(date +%s)" >> $STATUS_FILE
}

# 1. run 2 (full suite)
log_status "START: run 2"
DOCKER_DEFAULT_PLATFORM=linux/amd64 docker compose run --rm -T pickleball-generate python3 -u /pickleball/runtests.py 2>&1 | tee $LOG_DIR/phase3_run2.log
log_status "END: run 2"

# 2. run 3 (full suite)
log_status "START: run 3"
DOCKER_DEFAULT_PLATFORM=linux/amd64 docker compose run --rm -T pickleball-generate python3 -u /pickleball/runtests.py 2>&1 | tee $LOG_DIR/phase3_run3.log
log_status "END: run 3"

# 3. reduce-ancestor-library, fresh container and workspace, 5 times
log_status "START: fresh_1-5"
for i in {1..5}; do
  DOCKER_DEFAULT_PLATFORM=linux/amd64 docker compose run --rm -T pickleball-generate python3 -u /pickleball/runtests.py --fixtures reduce-ancestor-library 2>&1 | tee $LOG_DIR/phase3_fresh_$i.log
done
log_status "END: fresh_1-5 exit=$?"

# 4. reduce-ancestor-library, one reused workspace, 5 times
log_status "START: reused_1-5"
DOCKER_DEFAULT_PLATFORM=linux/amd64 docker compose run --rm -T pickleball-generate bash -c '
  for i in {1..5}; do
    python3 -u /pickleball/runtests.py --fixtures reduce-ancestor-library 2>&1 | tee /pickleball/research/logs/phase3_reused_$i.log
  done
'
log_status "END: reused_1-5 exit=$?"
echo "Queue finished at $(date)" >> $STATUS_FILE
