"""Stand-in for spidev that returns a mid-range SPAFiS pressure frame."""


class SpiDev:
    def open(self, bus, device):
        pass

    def close(self):
        pass

    def xfer2(self, request):
        return [0x20, 0x00, 0x00, 0x00]
