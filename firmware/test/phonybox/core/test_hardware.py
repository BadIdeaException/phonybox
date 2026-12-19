from phonybox.core.hardware import Hardware
from phonybox.core.message import NormalStatus, ErrorStatus
from phonybox.drivers.pn532 import Card, NFCError
from gpiozero import Button, LED
import asyncio
import contextlib
import threading
import pytest
import pytest_asyncio
from mocks.pn532 import MockPN532
from unittest.mock import ANY


CONTROL_DEFINITION = [
        ("btn_control", "button", 10),
        ("led_control1", "led", 11),
        ("led_control2", "led", 12),
        ("pn532_irq", "irq", 13)
    ]


@pytest.fixture(autouse=True)
def mock_pn532(monkeypatch):
    monkeypatch.setattr("phonybox.core.hardware.PN532", MockPN532)


@pytest_asyncio.fixture
async def hw():
    return Hardware(CONTROL_DEFINITION, outgoing=asyncio.Queue(), incoming=asyncio.Queue())


@pytest.mark.asyncio
class TestHardware:
    async def test_creates_controls(self, hw):
        with hw:
            for (name, kind, pin) in CONTROL_DEFINITION:
                if name == "pn532_irq":
                    continue
                assert name in hw.controls
                assert type(hw.controls[name]) == {
                        "button": Button, "led": LED
                    }[kind]
                assert hw.controls[name].pin.info.name == f"GPIO{pin}"


    async def test_unknown_control_kind(self):        
        with pytest.raises(ValueError):
            Hardware([("error_control", "unknown_kind", 5)], outgoing=asyncio.Queue(), incoming=asyncio.Queue())

    
    @pytest.mark.parametrize(("control_name", "event_name"), (("btn_control", "control"),))
    async def test_emits_events_on_control(self, hw, control_name, event_name):
        with hw:
            run_task = asyncio.create_task(hw.run(polling_timeout=0.1))
            control = hw.controls[control_name]
            if control.pin.pull == "up":
                control.pin.drive_low()
                release = control.pin.drive_high
            else:
                control.pin.drive_high()
                release = control.pin.drive_low

            try:
                event = await asyncio.wait_for(hw.outgoing.get(), timeout=0.1)
                assert event.type == "control"
                assert event.payload == event_name
            finally:
                release()
                run_task.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await run_task


    async def test_emits_events_on_card(self, hw):
        uri = "uri"
        card = Card("01020304050607", uri)
        with hw:
            run_task = asyncio.create_task(hw.run(polling_timeout=0.1))
            hw.pn532.present_card(card)

            try:
                event = await asyncio.wait_for(hw.outgoing.get(), timeout=0.1)
                assert event.type == "nfc_tag"
                assert event.payload == uri
            finally:
                hw.pn532.remove_card()
                run_task.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await run_task


    async def test_emits_events_on_failed_read(self, hw, mocker):
        uri = "uri"
        card = Card("01020304050607", uri)
        mocker.patch.object(hw.pn532, "wait_for_card", side_effect=NFCError)

        with hw:
            run_task = asyncio.create_task(hw.run(polling_timeout=0.1))
            hw.pn532.present_card(card)

            try:
                event = await asyncio.wait_for(hw.outgoing.get(), timeout=0.1)
                assert event.type == "error"
                assert isinstance(event.payload, NFCError)
            finally:
                hw.pn532.remove_card()
                run_task.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await run_task


    async def test_cleanup_on_context_manager_exit(self, hw):
        with hw:
            pass

        with pytest.raises(asyncio.QueueShutDown):
            hw.outgoing.put_nowait(None)
        for control in hw.controls.values():
            assert control.closed
        assert hw.pn532.irq.closed


    @pytest.mark.parametrize("status", [ 
        pytest.param({ "led_control1": 1 }, id="simple on"),
        pytest.param({ "led_control1": 0 }, id="simple off"),
        pytest.param({ "led_control1": 0, "led_control2": 0 }, id="complex both off"),
        pytest.param({ "led_control1": 1, "led_control2": 1 }, id="complex both on"),
        pytest.param({ "led_control1": 0, "led_control2": 1 }, id="complex mixed")
    ])
    async def test_receives_status(self, hw, status):
        with hw:
            run_task = asyncio.create_task(hw.run(polling_timeout=0.01))
            
            try:
                for control_name, value in status.items():
                    hw.controls[control_name].value = int(not value)
                    hw.incoming.put_nowait(NormalStatus(status))
                    await asyncio.sleep(0.01)
                    assert hw.controls[control_name].value == value
            finally:
                run_task.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await run_task


    async def test_consumes_errors(self, hw, mocker):
        both_blinked = threading.Barrier(2, timeout=0.1)
        def wait_until_both_blinked(**kwargs):
            both_blinked.wait()

        with hw:
            led1 = hw.controls["led_control1"]
            led2 = hw.controls["led_control2"]
            blink1 = mocker.patch.object(led1, "blink", side_effect=wait_until_both_blinked)
            blink2 = mocker.patch.object(led2, "blink", side_effect=wait_until_both_blinked)
            led1.on()
            led2.off()
            run_task = asyncio.create_task(hw.run(polling_timeout=0.01))
            
            try:
                pattern = { 
                    "n": 5, 
                    "on_time": 0.5,
                    "off_time": 0.5
                }
                hw.incoming.put_nowait(ErrorStatus(pattern))
                async with asyncio.timeout(0.1):
                    while not (blink1.called and blink2.called):
                        await asyncio.sleep(0.001)

                blink1.assert_called_once_with(n=pattern["n"], on_time=pattern["on_time"], off_time=pattern["off_time"], background=ANY)
                blink2.assert_called_once_with(n=pattern["n"], on_time=pattern["on_time"], off_time=pattern["off_time"], background=ANY)
                
                # Check original values were restored
                assert led1.value == 1
                assert led2.value == 0
            finally:
                run_task.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await run_task
