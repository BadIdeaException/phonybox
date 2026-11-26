from typing import Literal, Any
from dataclasses import dataclass
from phonybox.drivers.pn532.card import Card


@dataclass
class ControlEvent:
    type: Literal["control"]
    payload: str
    def __init__(self, payload: str):
        self.type = "control"
        self.payload = payload


@dataclass
class NFCEvent:
    type: Literal["nfc_tag"]
    payload: str
    def __init__(self, payload: str):
        self.type = "nfc_tag"
        self.payload = payload

@dataclass
class ErrorEvent:
    type: Literal["error"]
    payload: RuntimeError
    def __init__(self, payload: RuntimeError):
        self.type = "error"
        self.payload = payload


@dataclass
class NormalStatus:
    type: Literal["status"]
    payload: dict[str, int]
    def __init__(self, payload: dict[str, int]):
        self.type = "status"
        self.payload = payload

@dataclass
class ErrorStatus:
    type: Literal["error"]
    payload: dict[str, Any]
    def __init__(self, payload: dict[str, Any]):
        self.type = "error"
        self.payload = payload


type Event = ControlEvent | NFCEvent | ErrorEvent 
type Status = NormalStatus | ErrorStatus