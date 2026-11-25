from phonybox.drivers.pn532.card import Card
from gpiozero import GPIODevice
import time


class MockPN532:    
    def __init__(self, irq_pin, *, forced_timeout=0.1, **kwargs):
        self.irq = GPIODevice(irq_pin)
        if forced_timeout is not None:
            self.forced_timeout = forced_timeout
        self._card = None
        self._already_read = False


    def present_card(self, card: Card) -> None:
        self._card = card


    def remove_card(self):
        self._card = None
        self._already_read = False
    

    def wait_for_card(self, timeout=1):
        t0 = time.monotonic()
        while time.monotonic() < t0 + (self.forced_timeout if self.forced_timeout is not None else timeout):
            if self._card is not None and not self._already_read:
                self._already_read = True
                return bytes.fromhex(self._card.uid)


    def read_card(self, uid):
        return self._card


    def close(self):
        self.irq.close()
