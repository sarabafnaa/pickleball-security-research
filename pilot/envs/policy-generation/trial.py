"""Technical trial: the real generator and analyzer on a package made here. No registered library."""
import sys, json
from pathlib import Path
sys.path.insert(0, "/pilot")
import exp2_policies as p
entry = {"library_path": "toylib", "model_class": "toylib/model.py:<module>.ToyModel", "use_cpg": False}
copy, original = Path("/pickleball"), Path("/original")
core = Path("/pilot/policies/p1_core.json")
for policy in sys.argv[1:]:
    if policy.startswith("p5"): p.write_p5_cache(core, copy / "evaluation/cache-p5")
    r = p.generate(policy, copy, original, p.git(copy, "rev-parse", "HEAD"), ["toylib"], "TRIAL, made-up package",
                   core, {"toylib": entry})["libraries"]["toylib"]
    print(policy, r["status"], r["attempts"], r["minutes_last_run"])
