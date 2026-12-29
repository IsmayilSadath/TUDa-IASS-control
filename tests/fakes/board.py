"""Stand-in for the Blinka board module."""


def SPI():
    return None


def __getattr__(name):
    if name.startswith("D"):
        return name
    raise AttributeError(name)
