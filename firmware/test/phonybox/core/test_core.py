import pytest
import asyncio
import threading
from phonybox.drivers.pn532.errors import NFCError
from phonybox.core.hardware import Hardware
from phonybox.core.controller import Controller
from phonybox.drivers.pn532.card import Card
from phonybox.players.spotify import Spotify
from mocks.pn532 import MockPN532
from mocks.soloist import MockSoloistWebsocket
from unittest.mock import ANY
from gpiozero import LED


CONTROL_DEFINITION = [
        ("play_pause", "button", 10),
        ("next", "button", 11),
        ("prev", "button", 12),
        ("shuffle", "button", 13),
        ("repeat", "button", 14),
        ("shuffle", "led", 15),
        ("repeat_track", "led", 16),
        ("repeat_playlist", "led", 17),
        ("pn532_irq", "irq", 18)
    ]


@pytest.fixture(autouse=True)
def mock_pn532(monkeypatch):
    monkeypatch.setattr("phonybox.core.hardware.PN532", MockPN532)


@pytest.fixture
def hardware_controller(mocker):
    up = asyncio.Queue()
    down = asyncio.Queue()

    hw = Hardware(CONTROL_DEFINITION, incoming=down, outgoing=up)
    
    leds = [control for control in hw.controls.values() if isinstance(control, LED)]
    all_leds_blinked = threading.Barrier(len(leds), timeout=0.1)
    for led in leds:
        mocker.patch.object(led, "blink", side_effect=lambda **kwargs: all_leds_blinked.wait())

    controller = Controller(incoming=up, outgoing=down)
    controller.factories = [Spotify]

    return hw, controller


@pytest.mark.integration
@pytest.mark.asyncio
class TestCore:
    @pytest.mark.parametrize("uri", [
        "http://open.spotify.com/track/12345",
        "spotify:track:12345"
    ])
    async def test_present_known_card(self, hardware_controller, uri):
        hw, controller = hardware_controller
        card = Card("01020304050607", uri)

        with hw:        
            async with MockSoloistWebsocket(responses=[{
                "type": "command_result",
                "command": "play"
            }], host=Spotify.HOST, port=Spotify.PORT) as ws, asyncio.TaskGroup() as tg:
                tasks = [ tg.create_task(hw.run()), tg.create_task(controller.run()) ]

                try:
                    hw.pn532.present_card(card)
                    await asyncio.sleep(0.1)
                    hw.pn532.remove_card()

                    assert type(controller.current_player) is Spotify
                    assert { "type": "command", "command": "play", "uri": "spotify:track:12345" } in ws.received
                finally:
                    for task in tasks:
                        task.cancel()
                    await asyncio.wait(tasks)


    async def test_present_unknown_card(self, hardware_controller, mocker):
        hw, controller = hardware_controller
        controller.factories = [ mocker.Mock(spec=factory, wraps=factory) for factory in controller.factories ]
        card = Card("01020304050607", "https://somethingelse.com")

        with hw:        
            async with MockSoloistWebsocket(responses=[{
                "type": "command_result",
                "command": "play"
            }], host=Spotify.HOST, port=Spotify.PORT) as ws, asyncio.TaskGroup() as tg:
                tasks = [ tg.create_task(hw.run()), tg.create_task(controller.run()) ]

                try:
                    current_player = controller.current_player
                    hw.pn532.present_card(card)
                    await asyncio.sleep(0.1)
                    hw.pn532.remove_card()

                    assert controller.current_player is current_player
                    for factory in controller.factories:
                        factory.assert_not_called()

                    for led in (control for control in hw.controls.values() if isinstance(control, LED)):
                        led.blink.assert_called_once_with(background=ANY, **Controller.ERROR_UNKNOWN_PLAYER)
                finally:
                    for task in tasks:
                        task.cancel()
                    await asyncio.wait(tasks)


    async def test_bad_read(self, hardware_controller, mocker):
        hw, controller = hardware_controller
        card = Card("01020304050607", "http://open.spotify.com/track/12345")
        hw.pn532.read_card = mocker.Mock(side_effect=NFCError())

        with hw:        
            async with MockSoloistWebsocket(responses=[], host=Spotify.HOST, port=Spotify.PORT) as ws, asyncio.TaskGroup() as tg:
                tasks = [ tg.create_task(hw.run()), tg.create_task(controller.run()) ]

                try:
                    current_player = controller.current_player
                    hw.pn532.present_card(card)
                    await asyncio.sleep(0.1)
                    hw.pn532.remove_card()

                    assert controller.current_player is current_player
                    for led in (control for control in hw.controls.values() if isinstance(control, LED)):
                        led.blink.assert_called_once_with(background=ANY, **Controller.ERROR_BAD_NFC_READ)
                finally:
                    for task in tasks:
                        task.cancel()
                    await asyncio.wait(tasks)
