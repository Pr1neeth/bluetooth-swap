"""Pause and resume media through the Windows system media controls."""

import asyncio

from winrt.windows.media.control import (
    GlobalSystemMediaTransportControlsSessionManager,
    GlobalSystemMediaTransportControlsSessionPlaybackStatus as PlaybackStatus,
)


async def pause_if_playing(session):
    try:
        playback = session.get_playback_info()
    except OSError:
        return None  # The source may have closed after Windows listed it.
    if playback.playback_status != PlaybackStatus.PLAYING:
        return None
    if not playback.controls.is_pause_enabled:
        return False
    try:
        if not await asyncio.wait_for(session.try_pause_async(), timeout=3):
            return False
        # A player may acknowledge Pause before reporting the updated state.
        for _ in range(10):
            if session.get_playback_info().playback_status == PlaybackStatus.PAUSED:
                return True
            await asyncio.sleep(0.1)
        return session.get_playback_info().playback_status == PlaybackStatus.PAUSED
    except (OSError, TimeoutError):
        return False


async def resume_if_paused(session):
    try:
        playback = session.get_playback_info()
    except OSError:
        return None
    if playback.playback_status != PlaybackStatus.PAUSED:
        return None
    if not playback.controls.is_play_enabled:
        return False
    try:
        return await asyncio.wait_for(session.try_play_async(), timeout=3)
    except (OSError, TimeoutError):
        return False


async def pause_playing_sessions(sessions):
    sessions = tuple(sessions)
    results = await asyncio.gather(*(pause_if_playing(session) for session in sessions))
    paused = tuple(session for session, result in zip(sessions, results) if result is True)
    return paused, results.count(False)


async def resume_paused_sessions(sessions):
    results = await asyncio.gather(*(resume_if_paused(session) for session in sessions))
    return results.count(True), results.count(False)


async def _pause_laptop_media():
    manager = await asyncio.wait_for(
        GlobalSystemMediaTransportControlsSessionManager.request_async(), timeout=3
    )
    return await pause_playing_sessions(manager.get_sessions())


def pause_laptop_media():
    return asyncio.run(_pause_laptop_media())


def resume_laptop_media(sessions):
    return asyncio.run(resume_paused_sessions(sessions))
