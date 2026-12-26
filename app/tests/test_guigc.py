import gc
import re
import threading
from pathlib import Path

from tailprint import guigc

PACKAGE = Path(guigc.__file__).parent


class FakeWindow:
    def __init__(self):
        self.pending = []

    def after(self, ms, call):
        self.pending.append(call)

    def tick(self):
        due, self.pending = self.pending, []
        for call in due:
            call()


class TkLike:
    """Stands for a Tk font: it must only ever be deleted on the window's thread."""

    def __init__(self, seen):
        self.seen, self.cycle = seen, self   # only the memory cleanup can free it

    def __del__(self):
        self.seen.append(threading.current_thread())


def test_dead_window_objects_are_only_freed_on_the_window_thread():
    window, seen = FakeWindow(), []
    was_on, limits = gc.isenabled(), gc.get_threshold()
    try:
        gc.collect()
        guigc.guard(window)
        gc.set_threshold(1)                  # without the guard, any thread's next allocation cleans up
        TkLike(seen)
        worker = threading.Thread(target=lambda: [[{}] for _ in range(20000)])
        worker.start()
        worker.join()
        assert seen == []
        window.tick()
        assert seen == [threading.current_thread()]
        assert window.pending                # and it keeps running
    finally:
        gc.set_threshold(*limits)
        if was_on:
            gc.enable()


def test_every_window_with_its_own_loop_is_guarded():
    for path in PACKAGE.glob("*.py"):
        source = path.read_text(encoding="utf-8")
        windows = len(re.findall(r"^class \w+\(ctk\.CTk\):", source, re.M))
        assert source.count("guigc.guard(self)") == windows, path.name
