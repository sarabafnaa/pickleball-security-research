class Vocabulary:
    def __init__(self):
        self.words = {}


class Unrelated:
    pass


class Shape:
    def __init__(self, size):
        self.size = size

    def __reduce__(self):
        return make_shape, (self.size,)


def make_shape(size):
    return Shape(size)
