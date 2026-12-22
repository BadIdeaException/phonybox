from abc import ABC, abstractmethod
from .card import Card
from .errors import NFCError
import ndef


class Reader(ABC):
    def __init__(self, retries: int = 3, retry_delay: float = 0.1):
        if retries < 1:
            raise ValueError(f"Illegal value when creating NFC reader: retries must be at least 1 (was {retries}).")
        self.retries = retries
        
        if retry_delay <= 0:
            raise ValueError(f"Illegal value when creating NFC reader: retry_delay must be greater than 0 (was {retry_delay}).")
        self.retry_delay = retry_delay


    @abstractmethod
    def read_ndef_raw(self, uid: bytes) -> bytes:
        ...


    def read_ndef(self, uid: bytes) -> ndef.Record:
        ndef_raw = self.read_ndef_raw(uid)
        decoder = ndef.message_decoder(ndef_raw)
        return next(decoder)
