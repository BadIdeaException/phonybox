from .errors import NFCError, NDEFIncomplete


class NDEF:
    NDEF_TLV = 0x03
    NDEF_TERMINATOR = 0xFE

    def __init__(self, data: bytes = b""):
        self.data = bytearray()
        self.append(data)


    @staticmethod
    def _header_complete(header: bytes | bytearray) -> bool:
        return (len(header) >= 2 and header[1] < 0xFF) or len(header) >= 4


    @staticmethod
    def _get_size(data: bytes | bytearray) -> int:
        if not NDEF._header_complete(data):
            raise NDEFIncomplete(f"Could not determine NDEF size: header not filled yet")

        ndef_length = data[1]
        if ndef_length == 0xFF:
            ndef_length = int.from_bytes(data[2:4], "big")

        return ndef_length


    @staticmethod
    def _header_length(header: bytes | bytearray) -> int:
        if not NDEF._header_complete(header):
            raise NDEFIncomplete(f"Could not determine NDEF size: header not filled yet")
        return 2 if header[1] < 0xFF else 4


    def append(self, data: bytes):
        new_data = self.data + data
        old_length = len(self.data)
        new_length = old_length + len(data)

        if old_length == 0 and new_length > 0 and new_data[0] != NDEF.NDEF_TLV:
                raise NFCError(f"Malformed NDEF message: TLV identifier not found")
        if (new_length >= 2 and new_data[1] < 0xFF) or (new_length >= 4 and new_data[1] == 0xFF):
            ndef_size = NDEF._get_size(new_data)
            expected_length = ndef_size + NDEF._header_length(new_data) + 1
            if new_length >= expected_length and new_data[expected_length - 1] != NDEF.NDEF_TERMINATOR:
                # do not raise an error if new_length > expected_length, to enable passing whole blocks into append(), 
                # even though the NDEF terminator might be somewhere in the middle of that block
                raise NFCError(f"Malformed NDEF message: terminator not found")

        self.data = new_data


    @property
    def complete(self) -> bool:
        return NDEF._header_complete(self.data) and len(self.data) >= self.size + NDEF._header_length(self.data) + 1

    

    @property
    def header_length(self) -> int:
        return NDEF._header_length(self.data)

    
    @property
    def size(self) -> int:
        return NDEF._get_size(self.data)
    

    def payload(self) -> bytes:
        if not self.complete:
            raise NDEFIncomplete(f"Could not determine NDEF payload: not filled yet")

        start = NDEF._header_length(self.data)
        return bytes(self.data[start:start + self.size])
