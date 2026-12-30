import torch
from toylib.parts import Vocabulary, Shape


class ToyModel(torch.nn.Module):
    def __init__(self):
        super().__init__()
        self.vocabulary = Vocabulary()
        self.shape = Shape(3)


class ToyChild(ToyModel):
    pass
