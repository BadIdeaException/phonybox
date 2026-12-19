from phonybox.core.controller import Controller
from phonybox.core.message import ControlEvent, NFCEvent, ErrorEvent, NormalStatus, ErrorStatus
from phonybox.players.player import Player
from phonybox.drivers.pn532 import NFCError
from unittest.mock import Mock, MagicMock, AsyncMock
import contextlib
import asyncio
import pytest


@pytest.fixture
def controller():
    """
    Initialize a controller with a mocked current_player and two mock factories. 
    The first factory never wants, the second always wants and returns a mocked player.
    """
    outgoing = asyncio.Queue()
    incoming = asyncio.Queue()
    controller = Controller(outgoing=outgoing, incoming=incoming)

    factory1 = Mock()
    factory1.wants.return_value = False
    factory1.return_value = MagicMock(spec=Player)
    factory2 = Mock()
    factory2.wants.return_value = True
    factory2.return_value = MagicMock(spec=Player)

    controller.factories = [ factory1, factory2 ]

    controller.current_player = MagicMock(spec=Player)
    return controller


@pytest.mark.asyncio
class TestController:
    @pytest.mark.parametrize("event_name", [ "play_pause", "next", "prev" ])
    async def test_command(self, controller, event_name, mocker):
        spy = mocker.spy(controller, f"on_{event_name}")

        task = asyncio.create_task(controller.run())
        try:
            controller.incoming.put_nowait(ControlEvent(event_name))
            await asyncio.sleep(0)
            spy.assert_awaited_once()
        finally:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task


    @pytest.mark.parametrize("current_shuffle", [ True, False ], ids=["on", "off"])
    async def test_shuffle(self, controller, current_shuffle, mocker):
        player_shuffle = controller.current_player.shuffle
        player_shuffle.side_effect=lambda arg=None: current_shuffle if arg is None else arg

        task = asyncio.create_task(controller.run())
        try:
            controller.incoming.put_nowait(ControlEvent("shuffle"))
            await asyncio.sleep(0)
            new_shuffle = not current_shuffle
            player_shuffle.assert_awaited_with(new_shuffle)

            event = controller.outgoing.get_nowait()
            assert event.type == "status"
            assert event.payload == { "led_shuffle": int(new_shuffle) }
        finally:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task


    @pytest.mark.parametrize(("current_repeat", "next_repeat"), [ 
        pytest.param(Player.RepeatType.NONE, Player.RepeatType.PLAYLIST, id="none -> playlist"),
        pytest.param(Player.RepeatType.PLAYLIST, Player.RepeatType.TRACK, id="playlist -> track"),
        pytest.param(Player.RepeatType.TRACK, Player.RepeatType.NONE, id="track -> none")
    ])
    async def test_repeat(self, controller, current_repeat, next_repeat, mocker):
        player_repeat = controller.current_player.repeat
        player_repeat.side_effect=lambda arg=None: current_repeat if arg is None else arg

        task = asyncio.create_task(controller.run())
        try:
            controller.incoming.put_nowait(ControlEvent("repeat"))
            await asyncio.sleep(0)
            player_repeat.assert_awaited_with(next_repeat)

            event = controller.outgoing.get_nowait()
            assert event.type == "status"
            assert event.payload == {
                Player.RepeatType.NONE: Controller.STATUS_REPEAT_NONE,
                Player.RepeatType.TRACK: Controller.STATUS_REPEAT_TRACK,
                Player.RepeatType.PLAYLIST: Controller.STATUS_REPEAT_PLAYLIST
            }[next_repeat]
        finally:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task


    async def test_card_wanted(self, controller, mocker):
        uri = "mock_player_uri"
        
        factory1, factory2 = controller.factories
        # Get the player from the factory expected to respond to the call
        # Reset the factory's call count afterwards
        expected_player = factory2()
        factory2.reset_mock()

        task = asyncio.create_task(controller.run())
        try:
            controller.incoming.put_nowait(NFCEvent(uri))
            await asyncio.sleep(0)
            assert controller.current_player is expected_player
            for factory in controller.factories:
                factory.wants.assert_called_once_with(uri)

            factory1.assert_not_called()
            factory2.assert_called_once()
            
            expected_player.play.assert_awaited_with(uri)
        finally:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task


    async def test_card_none_want(self, controller, mocker):
        uri = "mock_player_uri"

        factory1, factory2 = controller.factories
        factory2.wants.return_value = False

        task = asyncio.create_task(controller.run())
        current_player = controller.current_player
        try:
            controller.incoming.put_nowait(NFCEvent(uri))
            await asyncio.sleep(0)
            for factory in controller.factories:
                factory.wants.assert_called_once_with(uri)

            factory1.assert_not_called()
            factory2.assert_not_called()            
            # Previously active player should not be changed
            assert controller.current_player is current_player

            error = controller.outgoing.get_nowait()
            assert isinstance(error, ErrorStatus)
            assert error.payload == Controller.ERROR_UNKNOWN_PLAYER
        finally:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task


    @pytest.mark.parametrize(("error", "expected_pattern"), [
        pytest.param(NFCError(), Controller.ERROR_BAD_NFC_READ, id="bad NFC read"),
        pytest.param(RuntimeError(), Controller.ERROR_UNKNOWN, id="unknown error")
    ])
    async def test_forward_errors(self, controller, error, expected_pattern):
        task = asyncio.create_task(controller.run())
        current_player = controller.current_player
        try:
            controller.incoming.put_nowait(ErrorEvent(error))
            await asyncio.sleep(0)

            assert controller.current_player is current_player

            error = controller.outgoing.get_nowait()
            assert isinstance(error, ErrorStatus)
            assert error.payload == expected_pattern
        finally:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task
