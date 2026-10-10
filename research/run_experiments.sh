#!/bin/bash

# 5 Fresh Runs (Separate containers)
for i in {1..5}; do
  echo "Fresh Run $i"
  DOCKER_DEFAULT_PLATFORM=linux/amd64 docker compose run --rm pickleball-generate python3 -u /pickleball/runtests.py --fixtures reduce-ancestor-library 2>&1 | tee research/logs/phase3_fresh_$i.log
done

# 5 Reused Runs (Same container)
echo "Reused Runs (1 container)"
DOCKER_DEFAULT_PLATFORM=linux/amd64 docker compose run --rm pickleball-generate bash -c '
  for i in {1..5}; do
    echo "Reused Run $i"
    python3 -u /pickleball/runtests.py --fixtures reduce-ancestor-library 2>&1 | tee /pickleball/research/logs/phase3_reused_$i.log
  done
'
