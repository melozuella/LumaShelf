"""Playback-scoped Windows idle sleep/display inhibition; no power-plan changes."""
import ctypes,sys

CONTINUOUS=0x80000000
SYSTEM_REQUIRED=0x00000001
DISPLAY_REQUIRED=0x00000002


class PlaybackPower:
    def __init__(self,set_state=None):
        self.active=False;self.set_state=set_state
        if self.set_state is None and sys.platform=='win32':
            self.set_state=ctypes.WinDLL('kernel32',use_last_error=True).SetThreadExecutionState
            self.set_state.argtypes=[ctypes.c_uint32];self.set_state.restype=ctypes.c_uint32
    def update(self,playing):
        playing=bool(playing)
        if playing==self.active:return True
        if self.set_state is not None:
            flags=CONTINUOUS | SYSTEM_REQUIRED | DISPLAY_REQUIRED if playing else CONTINUOUS
            if not self.set_state(flags):return False
        self.active=playing
        return True
    def release(self):return self.update(False)
