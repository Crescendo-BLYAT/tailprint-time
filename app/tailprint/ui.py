"""Window behaviour shared by the Server and Client: one fixed size, and no scrollbars anywhere."""
import customtkinter as ctk

WIDTH, HEIGHT = 920, 640        # of the main windows, before the system's display scaling
_MARGIN_W, _MARGIN_H = 20, 90   # room for the window frame, title bar and taskbar


def fit_scale(screen_w: float, screen_h: float, width=WIDTH, height=HEIGHT) -> float:
    """How much to shrink a window so it fits a screen of this many unscaled pixels (never enlarges)."""
    return min(1.0, (screen_w - _MARGIN_W) / width, (screen_h - _MARGIN_H) / height)


def fixed_window(win, width=WIDTH, height=HEIGHT):
    """Call before adding widgets. On a screen too small for the window, everything is drawn smaller."""
    dpi = ctk.ScalingTracker.get_window_scaling(win)
    scale = fit_scale(win.winfo_screenwidth() / dpi, win.winfo_screenheight() / dpi, width, height)
    if scale < 1:
        ctk.set_widget_scaling(scale)
        ctk.set_window_scaling(scale)
    win.geometry(f"{width}x{height}")
    win.resizable(False, False)


class Scroll(ctk.CTkScrollableFrame):
    """A list that moves with the mouse wheel, touchpad or arrow keys, without showing a scrollbar."""

    def __init__(self, master, **kw):
        kw.setdefault("fg_color", "transparent")
        super().__init__(master, **kw)
        self._scrollbar.grid_forget()   # forget, not remove: CustomTkinter would put it back on rescaling

    def move(self, amount: int, what="units"):
        if self.winfo_reqheight() > self._parent_canvas.winfo_height():
            self._parent_canvas.yview_scroll(amount, what)

    def top(self):
        self._parent_canvas.yview_moveto(0)

    def bottom(self):
        self.update_idletasks()
        self._parent_canvas.yview_moveto(1)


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
