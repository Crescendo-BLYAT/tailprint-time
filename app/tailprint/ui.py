"""Window behaviour shared by the Server and Client: one fixed size, and no scrollbars anywhere."""
import tkinter

import customtkinter as ctk

from .util import IS_WIN, ellipsize

WIDTH, HEIGHT = 920, 640        # of the main windows, before the system's display scaling
_MARGIN_W, _MARGIN_H = 20, 90   # room for the window frame, title bar and taskbar


def fit_scale(screen_w: float, screen_h: float, width=WIDTH, height=HEIGHT) -> float:
    """How much to shrink a window so it fits a screen of this many unscaled pixels (never enlarges)."""
    return min(1.0, (screen_w - _MARGIN_W) / width, (screen_h - _MARGIN_H) / height)


def screen_size(win):
    """The main screen in real pixels, to be divided by the display scaling once."""
    if IS_WIN:
        # Tk measured the screen before CustomTkinter made the program DPI aware, so what it says is
        # already divided by the scaling. Windows itself now answers in real pixels.
        import ctypes
        metrics = ctypes.windll.user32.GetSystemMetrics
        return metrics(0), metrics(1)
    return win.winfo_screenwidth(), win.winfo_screenheight()


def fixed_window(win, width=WIDTH, height=HEIGHT):
    """Call before adding widgets. On a screen too small for the window, everything is drawn smaller."""
    dpi = ctk.ScalingTracker.get_window_scaling(win)
    screen_w, screen_h = screen_size(win)
    scale = fit_scale(screen_w / dpi, screen_h / dpi, width, height)
    win.geometry(f"{width}x{height}")   # first: rescaling keeps the size the window has
    if scale < 1:
        ctk.set_widget_scaling(scale)
        ctk.set_window_scaling(scale)
    win.resizable(False, False)


def _screen_area(x, y):
    """(left, top, right, bottom) of the screen that has this point, without the taskbar."""
    if not IS_WIN:
        return None
    import ctypes
    from ctypes import wintypes

    class Info(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("monitor", wintypes.RECT), ("work", wintypes.RECT),
                    ("flags", wintypes.DWORD)]

    user32 = ctypes.windll.user32
    user32.MonitorFromPoint.restype = ctypes.c_void_p
    user32.GetMonitorInfoW.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    info = Info(size=ctypes.sizeof(Info))
    if not user32.GetMonitorInfoW(user32.MonitorFromPoint(wintypes.POINT(x, y), 2), ctypes.byref(info)):
        return None
    return info.work.left, info.work.top, info.work.right, info.work.bottom


def tip_place(x, y, width, height, area):
    """Where the tooltip goes for a pointer at x, y: below and to the right, but never off the screen."""
    left, top, right, bottom = area
    at_x = max(left, min(x + 12, right - width))
    at_y = y + 18 if y + 18 + height <= bottom else max(top, y - 12 - height)
    return at_x, at_y


def _fitted(text, width, measure) -> str:
    return ellipsize(text, min(width, 30 * measure("0")), measure)     # never more than 30 characters' width


def short(text, width, size=14, bold=False) -> str:
    """A name for a label `width` units wide, on one line. Call it from the window's own thread only."""
    return _fitted(text, width, ctk.CTkFont(size=size, weight="bold" if bold else "normal").measure)


def tip(widget, full):
    """Pointing at a cut name shows all of it. `full` is the text, or a function for one that changes;
    nothing shows while it is empty. Returns a function that takes the tooltip away."""
    box = []

    def hide(_event=None):
        while box:
            box.pop().destroy()

    def show(event):
        hide()
        text = full() if callable(full) else full
        if not text:
            return
        dark = ctk.get_appearance_mode() == "Dark"
        win = tkinter.Toplevel(widget)
        win.wm_overrideredirect(True)
        win.attributes("-topmost", True)
        # a plain Tk label isn't scaled with the display like the rest of the window, so do it here
        scale = ctk.ScalingTracker.get_widget_scaling(widget)
        font = (ctk.CTkFont().cget("family"), -round(13 * scale))
        tkinter.Label(win, text=text, font=font, wraplength=round(360 * scale), justify="left",
                      padx=round(8 * scale), pady=round(5 * scale),
                      bg="#2A2A32" if dark else "#FFFFFF", fg="#F5F5F8" if dark else "#14141C",
                      highlightthickness=1, highlightbackground="#3A3A44" if dark else "#D0D1DC").pack()
        win.update_idletasks()      # for its size
        area = _screen_area(event.x_root, event.y_root) or (0, 0, win.winfo_screenwidth(), win.winfo_screenheight())
        at_x, at_y = tip_place(event.x_root, event.y_root, win.winfo_reqwidth(), win.winfo_reqheight(), area)
        win.wm_geometry(f"+{at_x}+{at_y}")
        box.append(win)

    widget.bind("<Enter>", show, add="+")
    widget.bind("<Leave>", hide, add="+")
    widget.bind("<Destroy>", hide, add="+")
    return hide


def tip_if_cut(widget, full, shown):
    if shown.endswith("…") and shown != full:
        tip(widget, full)


class NameMenu(ctk.CTkOptionMenu):
    """A menu of names. A long one ends in "…" on the closed menu; the list and get() keep it whole."""

    def __init__(self, master, **kw):
        kw.setdefault("dynamic_resizing", False)     # or a long name pushes the page wider than the window
        super().__init__(master, **kw)
        self.bind("<Configure>", lambda e: self._fit(), add="+")
        self._hide_tip = tip(self, lambda: self._current_value if self._text_label.cget("text") != self._current_value else "")
        self._fit()

    def _fit(self):
        width = self.winfo_width()
        width = self._reverse_widget_scaling(width) if width > 1 else self._desired_width
        room = width - self._current_height - self._corner_radius - 8      # the arrow and the left edge
        self._text_label.configure(text=_fitted(self._current_value, room, self._font.measure))

    def _open_dropdown_menu(self):
        self._hide_tip()        # or it stays on top of the list it is next to
        super()._open_dropdown_menu()

    def set(self, value):
        super().set(value)
        self._fit()

    def _dropdown_callback(self, value):
        super()._dropdown_callback(value)
        self._fit()


class Scroll(ctk.CTkScrollableFrame):
    """A list that moves with the mouse wheel, touchpad or arrow keys, without showing a scrollbar."""

    def __init__(self, master, **kw):
        kw.setdefault("fg_color", "transparent")
        kw.setdefault("corner_radius", 0)   # or the list is inset by the cards' radius and lines up with nothing
        super().__init__(master, **kw)
        self._scrollbar.grid_forget()   # forget, not remove: CustomTkinter would put it back on rescaling

    def move(self, amount: int, what="units"):
        if self.winfo_reqheight() > self._parent_canvas.winfo_height():
            self._parent_canvas.yview_scroll(amount, what)

    def top(self):
        self._parent_canvas.yview_moveto(0)

    def reveal(self, widget):
        """Scrolls so that this direct child is at the top (or as near as the list allows)."""
        self.update_idletasks()
        self._parent_canvas.yview_moveto(widget.winfo_y() / max(1, self.winfo_reqheight()))


def scroll_keys(app):
    """Arrow and Page keys move the list on the page that is showing (app.current, app.pages)."""
    def find(widget):
        for child in widget.winfo_children():
            found = child if isinstance(child, Scroll) else find(child)
            if found:
                return found

    def press(amount, what):
        def handler(event):
            if str(event.widget.winfo_class()) in ("Entry", "Text"):
                return      # the keys belong to whatever is being typed in
            # CTkScrollableFrame is a frame inside a canvas, so look for it among the page's descendants
            area = find(app.pages[app.current])
            if area:
                area.move(amount, what)
        return handler

    for key, amount, what in (("<Up>", -3, "units"), ("<Down>", 3, "units"),
                              ("<Prior>", -1, "pages"), ("<Next>", 1, "pages")):
        app.bind_all(key, press(amount, what), add="+")
