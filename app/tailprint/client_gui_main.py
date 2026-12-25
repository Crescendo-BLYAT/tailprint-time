import sys


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if "--agent" in argv:              # Windows: background helper for the virtual printer
        from .agent import main as agent_main
        agent_main()
        return
    if "--pdf-service" in argv:        # macOS: a job from the Print dialog's PDF menu
        from .mac_print import handle
        handle(argv[argv.index("--pdf-service") + 1])
        return
    try:
        import tkinter  # noqa: F401
    except ImportError:
        sys.exit("The GUI needs Tk. Install it with: sudo apt install python3-tk\n"
                 "(or use the command line version: tailprint-time)")
    import customtkinter as ctk
    ctk.set_appearance_mode("system")
    ctk.set_default_color_theme("blue")
    files = [a for a in argv if not a.startswith("-")]
    if files:                          # opened with / sent to TailPrint Time: small print dialog
        from .client_gui import JobDialog
        JobDialog(files, delete_after="--delete-after" in argv).mainloop()
    else:
        from .client_gui import ClientApp
        app = ClientApp()
        if "--waiting" in argv:
            app.show("waiting")
        app.mainloop()


if __name__ == "__main__":
    main()
