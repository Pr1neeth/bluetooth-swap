import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

from windows_media import (
    PlaybackStatus,
    pause_playing_sessions,
    resume_paused_sessions,
)


def media_session(status, *, can_pause=True, accepts_pause=True):
    playback = SimpleNamespace(
        playback_status=status,
        controls=SimpleNamespace(is_pause_enabled=can_pause, is_play_enabled=True),
    )

    def pause():
        if accepts_pause:
            playback.playback_status = PlaybackStatus.PAUSED
        return accepts_pause

    def play():
        playback.playback_status = PlaybackStatus.PLAYING
        return True

    return Mock(
        get_playback_info=Mock(return_value=playback),
        try_pause_async=AsyncMock(side_effect=pause),
        try_play_async=AsyncMock(side_effect=play),
    )


class WindowsMediaTests(unittest.IsolatedAsyncioTestCase):
    async def test_pauses_playing_sessions_and_leaves_other_sessions_alone(self):
        playing = media_session(PlaybackStatus.PLAYING)
        paused = media_session(PlaybackStatus.PAUSED)
        stopped = media_session(PlaybackStatus.STOPPED)
        self.assertEqual(await pause_playing_sessions([playing, paused, stopped]), ((playing,), 0))
        playing.try_pause_async.assert_awaited_once()
        paused.try_pause_async.assert_not_called()
        stopped.try_pause_async.assert_not_called()

    async def test_reports_when_pause_is_disabled_or_declined(self):
        disabled = media_session(PlaybackStatus.PLAYING, can_pause=False)
        declined = media_session(PlaybackStatus.PLAYING, accepts_pause=False)
        self.assertEqual(await pause_playing_sessions([disabled, declined]), ((), 2))
        disabled.try_pause_async.assert_not_called()
        declined.try_pause_async.assert_awaited_once()

    async def test_resumes_only_sessions_paused_by_the_gesture(self):
        playing = media_session(PlaybackStatus.PLAYING)
        already_paused = media_session(PlaybackStatus.PAUSED)
        owned, _ = await pause_playing_sessions([playing, already_paused])
        self.assertEqual(await resume_paused_sessions(owned), (1, 0))
        playing.try_play_async.assert_awaited_once()
        already_paused.try_play_async.assert_not_called()

    async def test_resume_skips_a_session_that_has_already_started_playing(self):
        playing = media_session(PlaybackStatus.PLAYING)
        self.assertEqual(await resume_paused_sessions([playing]), (0, 0))
        playing.try_play_async.assert_not_called()
