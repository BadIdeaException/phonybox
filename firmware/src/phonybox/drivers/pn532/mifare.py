from adafruit_pn532.adafruit_pn532 import MIFARE_CMD_AUTH_A, PN532, BusyError
from .reader import Reader
from .errors import NFCError
import logging
from typing import override
from crccheck.crc import Crc8MifareMad
import time
import contextlib


logger = logging.getLogger(__name__)


class AuthenticationError(NFCError):
    def __init__(self, sector: int, uid: bytes):
        if sector == 0:
            super().__init__(f"Authentication failed for MAD sector on card {uid.hex()}")
        else:
            super().__init__(f"NDEF authentication failed for {sector} on card {uid.hex()}")


class MifareClassicReader(Reader):
    # Each card consists of 16 sectors, with sector 0 being metadata and the other being data
    SECTORS_PER_CARD = 16

    # Each sector consists of four 16-byte blocks: three data blocks and one sector trailer block c
    # containing authentication keys etc
    BLOCKS_PER_SECTOR = 4
    BLOCK_SIZE = 16

    # NFC Forum public keys used by MIFARE Classic NDEF.
    MAD_KEY_A = bytes.fromhex("a0 a1 a2 a3 a4 a5")
    NDEF_KEY_A = bytes.fromhex("d3 f7 d3 f7 d3 f7")

    # MIFARE Application Directory entry for NFC Forum NDEF.
    #
    # In the MAD, each sector gets a two-byte AID:
    #
    #   application code
    #   function cluster code
    #
    # The NDEF application is 03 e1.
    NDEF_AID = bytes.fromhex("03 e1")


    def __init__(self, pn532: PN532, retries: int = 3, retry_delay: float = 0.1):
        self.pn532 = pn532
        self.retries = retries
        self.retry_delay = retry_delay


    def _read_raw(self, uid: bytes) -> bytes:
        def authenticate(sector):
            """
            Authenticate for the sector
            """
            first_block = MifareClassicReader.BLOCKS_PER_SECTOR * sector
            key = MifareClassicReader.MAD_KEY_A if sector == 0 else MifareClassicReader.NDEF_KEY_A
            for i in range(self.retries):
                with contextlib.suppress(BusyError):
                    if self.pn532.mifare_classic_authenticate_block(uid, first_block, MIFARE_CMD_AUTH_A, key):
                        return
                if i < self.retries - 1:
                    time.sleep(self.retry_delay * (2 ** i))

            raise AuthenticationError(sector, uid)

        def read_block(block) -> bytes:
            data = None
            for i in range(self.retries):
                with contextlib.suppress(BusyError):
                    data = self.pn532.mifare_classic_read_block(block)
                    if data is not None and len(data) == MifareClassicReader.BLOCK_SIZE:
                        return bytes(data)

                if i < self.retries - 1:
                    time.sleep(self.retry_delay * (2 ** i))

            raise NFCError(f"Failed to read block {block}")


        # Read MAD 
        authenticate(0)
        mad = read_block(1) + read_block(2)
        # Check CRC
        actual_crc = mad[0]
        expected_crc = Crc8MifareMad.calc(mad[1:])
        if actual_crc != expected_crc:
            raise NFCError(f"CRC check failed: expected 0x{expected_crc:02x} but got 0x{actual_crc:02x}")

        # AIDs for the 15 data sectors. 
        aids = tuple(mad[2*sector:2*(sector + 1)] for sector in range(1, MifareClassicReader.SECTORS_PER_CARD))

        # Get which sectors actually contain NDEF data
        ndef_sectors = tuple(sector for sector, aid in enumerate(aids, start=1) if aid == MifareClassicReader.NDEF_AID)

        # Read raw contents of the NDEF sectors
        raw = bytearray()
        for sector in ndef_sectors:
            authenticate(sector)
            for block in range(MifareClassicReader.BLOCKS_PER_SECTOR -1):
                raw.extend(read_block(MifareClassicReader.BLOCKS_PER_SECTOR * sector + block))

        return bytes(raw)


    def _extract_ndef(self, data: bytes) -> bytes:
        if len(data) == 0:
            raise NFCError("Card contained no NDEF sectors")        

        if data[0] != 0x03:
            raise NFCError(f"Malformed NDEF message: found TLV to be {data[0]} instead of 0x03")
    
        if len(data) < 2:
            raise NFCError(f"Malformed NDEF message: could not determine NDEF length")
        ndef_length = data[1]
        start = 0x02
        if ndef_length == 0xFF:
            if len(data) < 4: 
                raise NFCError(f"Malformed NDEF message: could not determine NDEF length")
            ndef_length = int.from_bytes(data[2:4], "big")
            start += 2

        if start + ndef_length > len(data) - 1: # -1: there needs to be room for the terminator
            raise NFCError(f"NDEF payload of {ndef_length} bytes exceeds available data ({len(data) - start} bytes after TLV header)")
        if data[start + ndef_length] != 0xFE:
            raise NFCError(f"Malformed NDEF message: found terminator to be {data[start + ndef_length]} instead of 0xFE")

        return bytes(data[start:start + ndef_length])


    @override
    def read_ndef_raw(self, uid: bytes):
        raw = self._read_raw(uid)
        ndef_raw = self._extract_ndef(raw)

        return ndef_raw
