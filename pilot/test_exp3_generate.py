#!/usr/bin/env python3
"""Writes made-up model files with random weights, for the container tests of Experiment 3.

Nothing is downloaded and nothing is trained. It runs in the control image and writes a tar
archive to standard output:

    docker run --rm --network none IMAGE-control python3 /exp3/test_exp3_generate.py > files.tar
"""

import io
import os
import sys
import tarfile

os.environ.setdefault("YOLO_CONFIG_DIR", "/tmp")
out = os.fdopen(os.dup(1), "wb")
os.dup2(2, 1)  # libraries print to standard output

import torch  # noqa: E402

torch.manual_seed(1)


def saved(value, **options):
    buffer = io.BytesIO()
    torch.save(value, buffer, **options)
    return buffer.getvalue()


def ultralytics_model():
    from ultralytics import YOLO
    model = YOLO("yolov8n.yaml")
    model.save("/tmp/u.pt")
    with open("/tmp/u.pt", "rb") as handle:
        return handle.read()


def yolov5_model():
    import yolov5
    from yolov5.models.yolo import Model
    from pathlib import Path
    config = next(Path(yolov5.__file__).parent.rglob("yolov5n.yaml"))
    model = Model(str(config), ch=3, nc=80)
    model.names = {i: str(i) for i in range(80)}
    model.eval()
    return saved({"epoch": -1, "model": model, "ema": None})


def flair_model():
    from flair.data import Dictionary
    from flair.embeddings import CharacterEmbeddings
    from flair.models import SequenceTagger
    letters, tags = Dictionary(), Dictionary(add_unk=False)
    for letter in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ .,":
        letters.add_item(letter)
    letters.save("/tmp/letters")
    for tag in ("O", "S-PER", "S-ORG"):
        tags.add_item(tag)
    embeddings = CharacterEmbeddings(path_to_char_dict="/tmp/letters", char_embedding_dim=8, hidden_size_char=8)
    SequenceTagger(embeddings, tags, "ner", hidden_size=8).save("/tmp/flair.bin")
    with open("/tmp/flair.bin", "rb") as handle:
        return handle.read()


def pyannote_model():
    from pyannote.audio import Model
    from pyannote.audio.core.task import Problem, Resolution, Specifications
    from pyannote.audio.models.segmentation.debug import SimpleSegmentationModel
    model = SimpleSegmentationModel()
    assert isinstance(model, Model)
    model.specifications = Specifications(problem=Problem.MULTI_LABEL_CLASSIFICATION, resolution=Resolution.FRAME, duration=5.0, classes=["a", "b"])
    model.build()
    import lightning
    checkpoint = {"state_dict": model.state_dict(), "hyper_parameters": dict(model.hparams), "epoch": 0, "global_step": 0,
                  "pytorch-lightning_version": lightning.__version__}
    model.on_save_checkpoint(checkpoint)
    return saved(checkpoint)


FILES = {
    "tensors-zip.bin": lambda: saved({"weight": torch.ones(2, 3), "bias": torch.zeros(2)}),
    "tensors-old-format.bin": lambda: saved({"weight": torch.ones(2, 3)}, _use_new_zipfile_serialization=False),
    "module-zip.bin": lambda: saved(torch.nn.Sequential(torch.nn.Linear(2, 2), torch.nn.ReLU())),
    "module-old-format.bin": lambda: saved(torch.nn.Linear(2, 2), _use_new_zipfile_serialization=False),
    "ultralytics.pt": ultralytics_model,
    "yolov5.pt": yolov5_model,
    "flair.bin": flair_model,
    "pyannote.bin": pyannote_model,
}
with tarfile.open(fileobj=out, mode="w|") as archive:
    for name, make in FILES.items():
        try:
            content = make()
        except Exception as error:  # the library is not in this image
            print(f"{name} not made: {type(error).__name__}: {error}", file=sys.stderr)
            continue
        entry = tarfile.TarInfo(name)
        entry.size = len(content)
        archive.addfile(entry, io.BytesIO(content))
