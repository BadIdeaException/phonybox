import websockets.asyncio.server as websockets
import json


# Simple Websocket handler that just stores all received messages and
# answers them with pre-defined responses
class Handler:    
    def __init__(self, *, responses = []):
        self.received = []
        self.responses = responses


    async def handle(self, connection: websockets.ServerConnection):
            async for message in connection:
                answer = self.responses[len(self.received)]
                self.received.append(json.loads(message))
                await connection.send(json.dumps(answer))


class MockSoloistWebsocket:
    def __init__(self, responses: list, *, host: str, port: int):
        self.handler = Handler(responses=responses)
        self.host = host
        self.port = port


    @property
    def received(self) -> list:
        return self.handler.received


    async def __aenter__(self):
        self.websocket = await websockets.serve(self.handler.handle, host=self.host, port=self.port)
        return self


    async def __aexit__(self, exctype, exc, tb):
        self.websocket.close()
