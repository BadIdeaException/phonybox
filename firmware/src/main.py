#!/bin/env python3

from phonybox.core.hardware import Hardware
from phonybox.core.controller import Controller
from phonybox.core.message import Event, Status
import asyncio
from collections.abc import Iterable
from pathlib import Path
import yaml
import contextlib
from gpiozero import Device
from gpiozero.pins.lgpio import LGPIOFactory
import logging
from phonybox.players.spotify import Spotify


CONTROL_DEFINITION_PATHS: Iterable[Path] = [ Path(s) for s in (
    "~/.config/phonybox", 
    "/etc/phonybox"
)]

async def main() -> None:
    hardware_to_controller: asyncio.Queue[Event] = asyncio.Queue()
    controller_to_hardware: asyncio.Queue[Status] = asyncio.Queue()

    controls = None
    for path in CONTROL_DEFINITION_PATHS:
        with contextlib.suppress(OSError), (path / "controls.yaml").open(encoding="utf-8") as f:
            parsed = yaml.safe_load(f)
            if parsed is not None:
                controls = parsed
                break

    if controls is None:
        raise RuntimeError(f"Could not find controls.yaml in any of {", ".join(map(str, CONTROL_DEFINITION_PATHS))}")

    # Transform into tuples (name, pin, kind):
    controls = tuple((name, definition["kind"], definition["pin"]) for name, definition in controls.items())

    hw = Hardware(controls, incoming = controller_to_hardware, outgoing = hardware_to_controller)
    controller = Controller(incoming = hardware_to_controller, outgoing = controller_to_hardware)
    controller.factories = [ Spotify ]
    async with asyncio.TaskGroup() as tg:
        tg.create_task(hw.run())
        tg.create_task(controller.run())
        logging.getLogger("phonybox").info("Phonybox running")


if __name__ == "__main__":
    logging.basicConfig(level=logging.WARNING, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    logging.getLogger("phonybox").setLevel(logging.DEBUG)    
    # Use lgpio as the gpiozero backend
    Device.pin_factory = LGPIOFactory()    
    asyncio.run(main())
