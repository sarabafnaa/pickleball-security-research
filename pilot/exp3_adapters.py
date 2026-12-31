"""How each library opens a file, and its inference check. DRAFT. Tried
with generated files only (test_exp3_libraries.py), never with a published model.

Section 8 asks for "the same inference check" but does not define it. The calls and test
inputs below follow PickleBall's evaluation/enforcement/load*.py, where a check passes if
it raises no error. Opening and checking are separate here, so that a file that does not
open can be told apart from one that opens and then fails the check.
"""

import os

INPUTS = "/exp3/inputs"  # mounted read-only; the containers have no network


class Flair:
    def __init__(self):
        from flair.data import Sentence
        from flair.models import SequenceTagger
        self.sentence, self.tagger = Sentence, SequenceTagger

    def open_model(self, path):
        return self.tagger.load(path)

    def check(self, model):
        model.predict(self.sentence(
            "The experienced professor from Harvard University quickly analyzed the ancient "
            "manuscript while drinking coffee in New York last Sunday."))


class PyAnnote:
    def __init__(self):
        from pyannote.audio import Inference, Model
        self.inference, self.model = Inference, Model

    def open_model(self, path):
        return self.model.from_pretrained(path)

    def check(self, model):
        self.inference(model, step=2.5)(os.path.join(INPUTS, "test.wav"))


class YoloV5:
    def __init__(self):
        import yolov5
        self.library = yolov5

    def open_model(self, path):
        return self.library.load(path)

    def check(self, model):
        model(os.path.join(INPUTS, "zidane.jpg")).pred[0]


class Ultralytics:
    def __init__(self):
        import ultralytics
        self.library = ultralytics

    def open_model(self, path):
        return self.library.YOLO(path)

    def check(self, model):
        model.predict(os.path.join(INPUTS, "zidane.jpg"), save=False)


class PlainPickle:
    """For security files that belong to no library. There is no inference check."""

    def __init__(self):
        import pickle
        self.pickle = pickle

    def open_model(self, path):
        with open(path, "rb") as handle:
            return self.pickle.load(handle)

    def check(self, model):
        pass


class PlainTorch(PlainPickle):
    def __init__(self):
        import torch
        self.torch = torch

    def open_model(self, path):
        return self.torch.load(path, map_location="cpu", weights_only=False)


ADAPTERS = {
    "flair": Flair, "pyannote": PyAnnote, "yolov5": YoloV5, "ultralytics": Ultralytics,
    "pickle": PlainPickle, "torch": PlainTorch,
}
NO_INFERENCE = {"pickle", "torch"}
