"""Paired devices: one token each, and removing one really stops it."""
import json

from tailprint import devices
from tailprint.config import Config

from test_server import send, server  # noqa: F401  (the fixture)


def test_each_device_keeps_its_own_token(server):
    _, client, _ = server
    first = devices.pairing_token()
    assert client(token=first).get("/printers").status_code == 200
    second = devices.pairing_token()
    assert second != first
    assert client("100.64.0.2", second, "python-requests/2.32").get("/printers").status_code == 200
    assert client(token=first).get("/printers").status_code == 200   # still the same device
    assert sorted((d.kind, d.address) for d in devices.devices()) == [
        ("Android app", "100.64.0.1"), ("Computer", "100.64.0.2")]


def test_removing_a_device_stops_only_that_one(server):
    _, client, printed = server
    phone = client(token=devices.pairing_token())
    assert send(phone).status_code == 200
    laptop = client("100.64.0.2", devices.pairing_token())
    assert send(laptop).status_code == 200
    gone = next(d for d in devices.devices() if d.address == "100.64.0.1")
    assert devices.remove(gone.id) and not devices.remove(gone.id)
    assert send(phone).status_code == 401
    assert phone.get("/printers").status_code == 401
    assert send(laptop).status_code == 200
    assert len(printed) == 3


def test_a_refused_request_does_not_use_up_the_code(server):
    _, client, _ = server
    code = devices.pairing_token()
    assert client("8.8.8.8", code).get("/printers").status_code == 403
    assert devices.pairing_token() == code and not devices.devices()


def test_update_keeps_old_devices_until_the_shared_token_is_turned_off(server):
    cfg, client, _ = server
    devices._path().unlink()                                   # as 1.4.x left it: one token in config.json
    cfg.path.write_text(json.dumps({"token": "old-secret", "port": 9000}), encoding="utf-8")
    cfg = Config()
    assert cfg.get("port") == 9000 and "token" not in json.loads(cfg.path.read_text(encoding="utf-8"))
    phone, laptop = client(token="old-secret"), client("100.64.0.2", "old-secret", "python-requests/2")
    assert send(phone).status_code == 200 and send(laptop).status_code == 200
    rows = devices.devices()
    assert len(rows) == 2 and all(d.shared for d in rows)
    assert not devices.remove(rows[0].id)                      # one secret: they can only go together

    assert client(token=devices.pairing_token()).get("/printers").status_code == 200   # phone pairs again
    assert sorted(d.shared for d in devices.devices()) == [False, True]
    devices.turn_off_shared()
    assert send(laptop).status_code == 401
    assert [d.shared for d in devices.devices()] == [False]
    Config()                                                   # a restart doesn't bring it back
    assert send(laptop).status_code == 401


def test_new_install_has_no_shared_token_and_a_damaged_file_lets_nobody_in(server):
    _, client, _ = server
    assert not devices.shared_on()
    code = devices.pairing_token()
    client(token=code).get("/printers")
    devices._path().write_text("{broken", encoding="utf-8")
    assert client(token=code).get("/printers").status_code == 401
