import sys


def allow(port: int, allow_lan: bool) -> bool:
    """(Re)create the inbound Windows Firewall rule. Triggers a UAC prompt."""
    if sys.platform != "win32":
        return False
    import ctypes
    remote = "100.64.0.0/10" + (",LocalSubnet,10.0.0.0/8,172.16.0.0/12,192.168.0.0/16" if allow_lan else "")
    cmd = ("netsh advfirewall firewall delete rule name=TailPrint & "
           f"netsh advfirewall firewall add rule name=TailPrint dir=in action=allow protocol=TCP "
           f"localport={int(port)} remoteip={remote} profile=any")
    rc = ctypes.windll.shell32.ShellExecuteW(None, "runas", "cmd.exe", f"/c {cmd}", None, 0)
    return rc > 32
