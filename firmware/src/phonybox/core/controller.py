from phonybox.drivers.pn532.errors import NFCError
from phonybox.players.player import Player, PlayerFactory
from .message import Event, Status, NormalStatus, ErrorStatus
import asyncio


ERROR_DEFAULTS = { "on_time": 0.5, "off_time": 0.5 }

class Controller:    
    current_player: Player | None
    factories: list[PlayerFactory]
    incoming: asyncio.Queue[Event]
    outgoing: asyncio.Queue[Status]

    
    STATUS_SHUFFLE_ON = { "led_shuffle": 1 }
    STATUS_SHUFFLE_OFF = { "led_shuffle": 0 }
    STATUS_REPEAT_NONE = { "led_repeat_track": 0, "led_repeat_playlist": 0 }
    STATUS_REPEAT_PLAYLIST = { "led_repeat_track": 0, "led_repeat_playlist": 1 }
    STATUS_REPEAT_TRACK = { "led_repeat_track": 1, "led_repeat_playlist": 0 }

    
    ERROR_UNKNOWN = { "n": 5, **ERROR_DEFAULTS }
    ERROR_BAD_NFC_READ = { "n": 3, **ERROR_DEFAULTS }
    ERROR_UNKNOWN_PLAYER = { "n": 4, **ERROR_DEFAULTS }
    ERROR_NO_INTERNET = { "n": 3, "on_time": 0.75, "off_time": 0.25 }


    def __init__(self, *, incoming: asyncio.Queue[Event], outgoing: asyncio.Queue[Status]):
        self.current_player = None
        self.incoming = incoming
        self.outgoing = outgoing
        self.factories = []


    async def on_play_pause(self) -> None:
        assert self.current_player is not None
        if await self.current_player.is_playing():
            await self.current_player.pause()
        else:
            await self.current_player.play()


    async def on_next(self) -> None:
        assert self.current_player is not None
        await self.current_player.next()


    async def on_prev(self) -> None:
        assert self.current_player is not None
        await self.current_player.prev()


    async def on_shuffle(self) -> None:
        assert self.current_player is not None
        shuffle = await self.current_player.shuffle()
        shuffle = await self.current_player.shuffle(not shuffle)
        status = getattr(Controller, f"STATUS_SHUFFLE_{"ON" if shuffle else "OFF"}")
        self.outgoing.put_nowait(NormalStatus(status))


    async def on_repeat(self) -> None:
        assert self.current_player is not None
        repeat = await self.current_player.repeat()
        repeat = await self.current_player.repeat(Player.RepeatType((repeat + 1) % 3))
        status = getattr(Controller, f"STATUS_REPEAT_{repeat.name.upper()}")
        self.outgoing.put_nowait(NormalStatus(status))


    async def run(self) -> None:
        while True:
            event = await self.incoming.get()
            match event.type:
                case "error":
                    match event.payload:
                        case NFCError(): 
                            pattern = Controller.ERROR_BAD_NFC_READ
                        case _: 
                            pattern = Controller.ERROR_UNKNOWN
                    
                    self.outgoing.put_nowait(ErrorStatus(pattern))                    

                case "nfc_tag":
                    uri = event.payload  
                    try:
                        player_factory = next(player for player in self.factories if player.wants(uri))
                    except StopIteration:
                        # There is no known player for this. 
                        self.outgoing.put_nowait(ErrorStatus(Controller.ERROR_UNKNOWN_PLAYER))
                        continue

                    self.current_player = player_factory()
                    if self.current_player is not None:
                        await self.current_player.play(uri)

                case "control":
                    if self.current_player is not None: 
                        await getattr(self, f"on_{event.payload}")()
