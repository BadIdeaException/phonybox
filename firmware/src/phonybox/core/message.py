from typing import Literal, Any
from dataclasses import dataclass
from phonybox.drivers.pn532.card import Card


@dataclass
class ControlMessage:
    type: Literal["control"]
    payload: str
    def __init__(self, payload: str):
        self.type = "control"
        self.payload = payload


@dataclass
class NFCMessage:
    type: Literal["nfc_tag"]
    payload: str
    def __init__(self, payload: str):
        self.type = "nfc_tag"
        self.payload = payload

@dataclass
class StatusMessage:
    type: Literal["status"]
    payload: dict[str, int]
    def __init__(self, payload: dict[str, int]):
        self.type = "status"
        self.payload = payload

@dataclass
class ErrorMessage:
    type: Literal["error"]
    payload: dict[str, Any]
    def __init__(self, payload: dict[str, Any]):
        self.type = "error"
        self.payload = payload


type Message = ControlMessage | NFCMessage | StatusMessage | ErrorMessage