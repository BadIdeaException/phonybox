from __future__ import annotations
from gpiozero import Button, LED
import asyncio
import contextlib
import threading
import functools
from collections.abc import Callable, Iterable
from phonybox.drivers.pn532 import Card, PN532, NFCError
from .message import Event, ControlEvent, NFCEvent, ErrorEvent, Status
from typing import Literal
import logging


logger = logging.getLogger(__name__)


type ControlDefinition = tuple[str, Literal["button", "led", "irq"], int]

type Control = Button | LED


class Hardware:
    controls: dict[str, Control]

    # Message channels
    outgoing: asyncio.Queue[Event]
    incoming: asyncio.Queue[Status]


    def __init__(self, controls: Iterable[ControlDefinition], *, outgoing: asyncio.Queue[Event], incoming: asyncio.Queue[Status]):
        self.controls = {}
        self.incoming = incoming
        self.outgoing = outgoing
        try:
            irq_pin = None
            for (name, kind, pin) in controls:
                if kind == "button":                    
                    self.controls[name] = Button(pin, bounce_time=0.05)
                elif kind == "led":
                    self.controls[name] = LED(pin)
                elif kind == "irq":
                    irq_pin = pin
                else:
                    raise ValueError(f"Error creating {name} on pin {pin}: {kind} is not a recognized device type")

            self.pn532 = PN532(irq_pin=irq_pin)
        except:
            self.close()
            raise


    async def run(self, polling_timeout: int = 1) -> None:
        async def watch_button(event_name: str, button: Button):
            while True:
                await asyncio.to_thread(button.wait_for_press, timeout=polling_timeout)
                if not button.is_pressed:
                    continue

                await asyncio.to_thread(button.wait_for_release)
                logger.debug(f"Button press for {event_name} detected")
                self.outgoing.put_nowait(ControlEvent(event_name))

        async def watch_nfc():
            while True:
                try:
                    uid = await asyncio.to_thread(self.pn532.wait_for_card, timeout=polling_timeout)                    
                    if uid is not None:                    
                        card = await asyncio.to_thread(self.pn532.read_card, uid)
                        if hasattr(card.ndef, "uri"):
                            logger.debug(f"Card read with URI {card.ndef.uri}")
                            self.outgoing.put_nowait(NFCEvent(card.ndef.uri))                            
                        else:                            
                            logger.debug(f"Unknown card type presented: {str(card.ndef)}")
                except NFCError as e:
                    self.outgoing.put_nowait(ErrorEvent(e))

        async def watch_incoming():
            while True:
                message = await self.incoming.get()
                if message.type == "status":
                    for control_name, value in message.payload.items():
                        self.controls[control_name].value = value
                elif message.type == "error":
                    def blink(led, pattern):
                        status = led.value
                        led.blink(background=False, **pattern)
                        led.value = status

                    async with asyncio.TaskGroup() as tg:
                        for led in [ control for control in self.controls.values() if isinstance(control, LED) ]:
                            tg.create_task(asyncio.to_thread(blink, led, message.payload))
                            

        async with asyncio.TaskGroup() as tg:
            for name, control in self.controls.items():
                if isinstance(control, Button):
                    event_name = name[4:] # strip btn_ prefix
                    tg.create_task(watch_button(event_name, control))

            tg.create_task(watch_nfc())
            tg.create_task(watch_incoming())


    def close(self):
        self.outgoing.shutdown(immediate=True)
        self.incoming.shutdown(immediate=True)
        for control in self.controls.values():
            if isinstance(control, LED):
                control.off()
            control.close()
        if hasattr(self, "pn532"):
            self.pn532.close()


    def __enter__(self):
        return self


    def __exit__(self, exctype, exc, tb):
        self.close()


    def __exit__(self, exctype, exc, tb):
        self.close()
