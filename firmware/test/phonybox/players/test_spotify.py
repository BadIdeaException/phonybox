import pytest
from phonybox.players.spotify import Spotify, ProtocolError
from mocks.soloist import MockSoloistWebsocket
import re


@pytest.fixture
def spotify():
    return Spotify()


class TestSpotify:
    @pytest.mark.asyncio
    @pytest.mark.parametrize(("command", "spotify_command"), [
            ("play", "play"),
            ("pause", "pause"),
            ("next", "skip_next"),
            ("prev", "skip_prev")
        ], 
        ids=[ "play", "pause", "next", "prev" ])
    async def test_basic_command(self, spotify, command, spotify_command):
        async with MockSoloistWebsocket(responses = [{
            "type": "command_result",
            "command": spotify_command
        }], host=spotify.host, port=spotify.port) as ws:
            method = getattr(spotify, command)
            await method()
            
            assert ws.received == [
                { "type": "command", "command": spotify_command }
            ]


    @pytest.mark.asyncio
    @pytest.mark.parametrize("input", [
        "spotify:track:12345",
        "https://open.spotify.com/track/12345" # should be transformed to spotify:track:12345
    ])
    async def test_play_with_resource(self, spotify, input):
        async with MockSoloistWebsocket(responses = [{
            "type": "command_result",
            "command": "play"
        }], host="127.0.0.1", port=spotify.port) as ws:
            await spotify.play(input)
            assert ws.received == [
                { "type": "command", "command": "play", "uri": "spotify:track:12345" }
            ]

    @pytest.mark.asyncio
    async def test_error_from_command(self, spotify):
        message = "Error message"

        async with MockSoloistWebsocket(responses = [
            { "type": "error", "message": message }
        ], host="127.0.0.1", port=spotify.port):
            with pytest.raises(ProtocolError, match=message):
                await spotify.pause()
            

    @pytest.mark.asyncio
    async def test_command_mismatch(self, spotify):
        async with MockSoloistWebsocket(responses = [
            { "type": "command_result", "command": "play" }
        ], host="127.0.0.1", port=spotify.port):
            with pytest.raises(ProtocolError, match=re.compile("command mismatch", re.I)):
                await spotify.pause()


    @pytest.mark.asyncio
    async def test_get_shuffle(self, spotify):
        async with MockSoloistWebsocket(responses = [
            { "type": "playback_state", "options": { "shuffle": False }}
        ], host="127.0.0.1", port=spotify.port):
            result = await spotify.shuffle()
            assert result == False


    @pytest.mark.asyncio
    async def test_set_shuffle(self, spotify):
        async with MockSoloistWebsocket(responses = [
            { "type": "command_result", "command": "set_shuffle" },
            { "type": "playback_state", "options": { "shuffle": False }}
        ], host="127.0.0.1", port=spotify.port) as ws:
            await spotify.shuffle(False)
            assert ws.received[0] == { "type": "command", "command": "set_shuffle", "enabled": False }        


    @pytest.mark.asyncio
    @pytest.mark.parametrize(("spotify_repeat", "repeat"), [ 
        ("off", Spotify.RepeatType.NONE), 
        ("track", Spotify.RepeatType.TRACK),
        ("context", Spotify.RepeatType.PLAYLIST)
    ], ids=[ "Spotify.RepeatType.NONE", "Spotify.RepeatType.TRACK", "Spotify.RepeatType.PLAYLIST"])
    async def test_get_repeat(self, spotify, spotify_repeat, repeat):
        async with MockSoloistWebsocket(responses = [
            { "type": "playback_state", "options": { "repeat": spotify_repeat }}
        ], host="127.0.0.1", port=spotify.port):
            result = await spotify.repeat()
            assert result is repeat


    @pytest.mark.asyncio
    @pytest.mark.parametrize(("repeat", "sequence"), [ 
        (Spotify.RepeatType.NONE, [{ "kind": "track", "value": False }, { "kind": "context", "value": False }] ),
        (Spotify.RepeatType.TRACK, [{ "kind": "context", "value": False }, { "kind": "track", "value": True }] ),
        (Spotify.RepeatType.PLAYLIST, [{ "kind": "track", "value": False }, { "kind": "context", "value": True }]),
    ], ids=[ "Spotify.RepeatType.NONE", "Spotify.RepeatType.TRACK", "Spotify.RepeatType.PLAYLIST"])
    async def test_set_repeat(self, spotify, repeat, sequence):
        async with MockSoloistWebsocket(responses = [
            { "type": "command_result", "command": f"set_repeat_{item["kind"]}", "enabled": item["value"] } for item in sequence
        ] + [
            { "type": "playback_state", "options": { "repeat": ["off","track","context"][repeat.value] }}
        ], host="127.0.0.1", port=spotify.port) as ws:
            await spotify.repeat(repeat)
            assert ws.received[0:2] == [
                { "type": "command", "command": f"set_repeat_{item["kind"]}", "enabled": item["value"] } for item in sequence
            ]


    @pytest.mark.asyncio
    async def test_is_playing(self, spotify):
        async with MockSoloistWebsocket(responses = [
            # See https://developer.spotify.com/documentation/soloist/reference/websocket-api
            { "type": "playback_state", "status": "playing" },
            { "type": "playback_state", "status": "buffering" },
            { "type": "playback_state", "status": "paused" },
            { "type": "playback_state", "status": "idle" }
        ], host="127.0.0.1", port=spotify.port):
            assert await spotify.is_playing()
            assert await spotify.is_playing()
            assert not await spotify.is_playing()
            assert not await spotify.is_playing()


    @pytest.mark.parametrize("input", [ 
        "http://open.spotify.com/track/12345",
        "http://open.spotify.com/playlist/67890",
        "https://open.spotify.com/track/12345",
        "https://open.spotify.com/playlist/67890",
        "spotify:track:12345",
        "spotify:playlist:67890",
    ])
    def test_wants(self, input):
        assert Spotify.wants(input)


    @pytest.mark.parametrize("input", [
        "https://somethingelse.com/12345",
        "somethingelse:xyz:123",
    ])
    def test_wants_not(self, input):
        assert not Spotify.wants(input)
