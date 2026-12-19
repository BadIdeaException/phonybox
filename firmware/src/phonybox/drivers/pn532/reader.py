from abc import ABC, abstractmethod
from .card import Card
import ndef


class Reader(ABC):
    def __init__(self, uid: bytes):
        self.uid = uid


    @abstractmethod
    def read_ndef_raw(self, uid: bytes) -> bytes:
        ...


    def read_ndef(self, uid: bytes) -> ndef.Record:
        ndef_raw = self.read_ndef_raw(uid)
        decoder = ndef.message_decoder(ndef_raw)
        return next(decoder)
