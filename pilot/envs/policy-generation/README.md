# Policy generation environment of Experiment 2

This builds PickleBall's analyzer (Joern `0e2e8ef6f15f8d3c5423563a31ee6713be5d35dc` with PickleBall's `joern.diff`) and runs PickleBall's `generate-policies.py` without network.

| File | Purpose |
| --- | --- |
| `Dockerfile` | The image that was used on 29 December 2026. Same steps as PickleBall's `Dockerfile.generate`; the differences are listed at its top |
| `pace.py` | Local pass-through to Google's public Maven Central mirror. It spaces the requests. Its folder also held `gradle-tooling-api` 8.3 from Joern's official release 2.0.385, because that file is not on Maven Central |
| `box.sh` | One generation step in a container: no network, 13 GB of memory, no swap. Records time and peak memory |
| `generate.sh` | All four policies, one after the other |
| `toylib/`, `trial.py` | A package made up for this study, and the technical trial with it |
| `compare.py` | Compares two generations. Prints only whether they are equal |

**To repeat it elsewhere,** the simplest route is PickleBall's own `Dockerfile.generate`, on a machine that can reach Debian, Oracle and Maven Central. The four `--mount=type=secret` files in this Dockerfile belong to the network of the machine used here and contain nothing about the study. The scripts expect the folders named in `box.sh` under `~/w`.

The paths, commits and hashes of the real run are in `generation.json` beside each policy.
