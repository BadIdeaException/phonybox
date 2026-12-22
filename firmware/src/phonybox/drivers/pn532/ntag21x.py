from adafruit_pn532.adafruit_pn532 import MIFARE_CMD_AUTH_A, PN532, BusyError
from .reader import Reader
from .errors import NDEFIncomplete, NFCError
from .ndef import NDEF
from enum import IntEnum
import logging
from typing import override
import time
import contextlib


logger = logging.getLogger(__name__)


class NTAG21xReader(Reader):
    PAGE_SIZE = 4


    class TagType(IntEnum):
        NTAG_213 = 0x12
        NTAG_215 = 0x3E
        NTAG_216 = 0x6D


    def __init__(self, pn532: PN532, retries: int = 3, retry_delay: float = 0.1):
        super().__init__(retries=retries, retry_delay=retry_delay)
        self.pn532 = pn532


    @override
    def read_ndef_raw(self, uid):
        def read_page(page: int) -> bytes:
            data = None
            for i in range(self.retries):
                with contextlib.suppress(BusyError):
                    data = self.pn532.ntag2xx_read_block(page)
                    if data is not None and len(data) == NTAG21xReader.PAGE_SIZE:
                        return bytes(data)
                
                if i < self.retries - 1:                    
                    time.sleep(self.retry_delay * (2 ** i))

            raise NFCError(f"Failed to read page {page}")

        preamble = bytearray()
        for page in range(0x04):
            preamble.extend(read_page(page))

        # See https://docs.nxp.com/bundle/NTAG213_215_216/page/topics/memory_organization.html    
        cc = preamble[NTAG21xReader.PAGE_SIZE * 0x03 : NTAG21xReader.PAGE_SIZE * 0x04]

        if cc[0] != 0xE1:
            raise NFCError("Not an NFC Forum Type 2 Tag")
        if cc[1] != 0x10:
            raise NFCError(f"Unsupported Type 2 mapping version: 0x{cc[1]:02x}")

        if cc[2] == NTAG21xReader.TagType.NTAG_213:
            max_size = 144 
        elif cc[2] == NTAG21xReader.TagType.NTAG_215:
            max_size = 496
        elif cc[2] == NTAG21xReader.TagType.NTAG_216:
            max_size = 872
        else:
            raise NFCError(f"Unknown NTAG type 0x{cc[2]:02x}")
        logger.debug(f"Identified NTAG21xReader specifically as {NTAG21xReader.TagType(cc[2]).name}")

        # Determine length of NDEF
        header = read_page(0x04)
        ndef_raw = NDEF(header)

        if (total_size := ndef_raw.size + ndef_raw.header_length + 1) > max_size:
            raise NFCError(f"Determined NDEF length of {total_size} bytes exceeds maximum available size of {max_size}")
        
        page = 1
        while not ndef_raw.complete:
            ndef_raw.append(read_page(0x04 + page))
            page += 1

        try:
            return ndef_raw.payload()
        except NDEFIncomplete as e:
            raise NFCError(str(e)) from e
