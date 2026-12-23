import sys


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if "--agent" in argv:              # Windows: background helper for the virtual printer
        from .agent import main as agent_main
        agent_main()
        return
    try:
        import tkinter  # noqa: F401
    except ImportError:
        sys.exit("The GUI needs Tk. Install it with: sudo apt install python3-tk\n"
                 "(or use the command line version: tailprint-time)")
    import customtkinter as ctk
    from .client_gui import ClientApp
    ctk.set_appearance_mode("system")
    ctk.set_default_color_theme("blue")
    ClientApp([a for a in argv if not a.startswith("-")], delete_after="--delete-after" in argv).mainloop()


if __name__ == "__main__":
    main()
