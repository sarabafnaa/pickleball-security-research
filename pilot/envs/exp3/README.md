# Loading environments of Experiment 3

One environment per library, each with and without PickleBall's enforcer. Section 11 of the preregistration asks for PyTorch 2.5.0 and for the library version that matches the commit used in the static analysis.

| Library | Commit from `evaluation/setup/fetch.sh` | Position | Packages up to (UTC) | Only as source on PyPI |
| --- | --- | --- | --- | --- |
| Ultralytics | `b18007e5af5ed71ff810d0b72d13cec4cac11709` | 5 commits after 8.3.98 | 2025-03-29 00:58:56 | none |
| YOLOv5 | `40a188792bca82b8285549edb2c318b9d73bcd47` | release 7.0.14 | 2024-11-11 21:29:27 | `fire` |
| Flair | `c6742125333ade6af72ecec09d93db3be93f1109` | 41 commits after 0.14.0 | 2024-10-30 00:00:00 | `docopt,intervaltree,langdetect,pptree,sqlitedict,wikipedia-api` |
| PyAnnote | `0ea4c025ee048c36d74ccdb8b3f4939a27ad729b` | 3 commits after 3.3.1 | 2024-10-30 00:00:00 | `antlr4-python3-runtime,docopt,julius` |

**The library** is installed from its source at that commit, because only YOLOv5's commit is a release. PickleBall's patches for the static analysis are not applied. They change what the analyzer sees, not what a user loads. The patches of PickleBall's own loading images are not applied either. `flair.patch` and `pyannote.patch` record which attributes of one model class are read. `flair_data.patch` turns off Flair's automatic split of training data into test and development parts.

**Its dependencies** are what the library itself asks for at that commit, in the newest versions that existed at the date above. The date is the commit's own. For Flair and PyAnnote it is later, because PyTorch 2.5.0 and transformers 4.46.1, which PickleBall's enforcer image fixes, are newer than those commits. PyAnnote uses numpy 1.26.3, as in PickleBall's image. Its list also has `pyscaffold`, which its own build asks for.

**One replacement:** `opencv-python` is replaced by `opencv-python-headless`, the same library without windows, because the base image has no graphics libraries.

**Open point: `brouhaha-vad`.** PickleBall's PyAnnote loading image also installs this package, from the newest state of its repository. This environment does not. A model that uses its classes probably needs it to load. That was not tested. `pyannote/brouhaha` itself is not in the Experiment 2 listing, because it needs an account. Whether other repositories use these classes is an open question. Round 8 does not say what applies, so it is decided before any model of the sample is loaded:

- *Leave it out.* If the model fails the check without a policy, it is skipped and logged, and the next repository of its group is tried. The reason would be the environment, not the model.
- *Add it,* at a fixed commit. PyAnnote's environment is then closer to PickleBall's, and the lock file and the tests are made again. The newest commit before 30 October 2024 (`697f6a35`) asks for exactly `pyannote.audio==3.2.0`, while the analysed commit is 3.3.1, so it could only be installed against its own requirement.

The lock files were made with uv, for example:

```
uv pip compile flair.in --python-version 3.11 --python-platform x86_64-manylinux_2_28 --generate-hashes \
  --exclude-newer 2024-10-30T00:00:00Z --no-emit-package opencv-python --no-annotate -o flair.lock
```

To build one, in `pilot/`:

```
bash envs/exp3/build.sh exp3-flair envs/exp3/flair.lock 2.5.0 docopt,intervaltree,langdetect,pptree,sqlitedict,wikipedia-api \
  https://github.com/flairNLP/flair@c6742125333ade6af72ecec09d93db3be93f1109
```
