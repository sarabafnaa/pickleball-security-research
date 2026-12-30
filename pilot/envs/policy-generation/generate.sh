# generate.sh PREFIX COPY  All four policies, one after the other, each in its own closed container.
for policy in p2 p3 p5 p5_59; do
  core=""; [ $policy = p5 ] && core="--core /pilot/policies/p1_core.json"
  [ $policy = p5_59 ] && core="--core /pickleball/evaluation/weights-only/weightsonly.json"
  bash ~/w/run/box.sh $1-$policy $2 python3 /pilot/exp2_policies.py generate --candidate-run --policy $policy \
    --copy /pickleball --original /original --commit 9f69c87af77806421350bccf26bf8152852ae3b9 $core
  grep -E "^(p[0-9_]+ |STOPPED)" ~/w/run/$1-$policy/output.txt || echo "$policy: no result line"
done
