"""Lets Python's memory cleanup run only on the window's thread.

Cleanup normally starts on whichever thread happens to allocate next. If that thread finds a dead Tk font or
image, deleting it has to wait for the window's thread. When the window's thread is at that moment waiting for
this very thread to start, neither moves again and the window freezes. So automatic cleanup is switched off
and the window runs it itself on a timer."""
import gc

EVERY_MS = 5000


def guard(window):
    """Call from the window's own thread, before it starts any other thread."""
    gc.disable()

    def collect():
        gc.collect()
        window.after(EVERY_MS, collect)

    window.after(EVERY_MS, collect)
