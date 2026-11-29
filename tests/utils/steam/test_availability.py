import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.utils.steam import availability


def test_find_steam_executable_returns_none_on_linux(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(availability.sys, "platform", "linux")

    assert availability._find_steam_executable() is None


def test_find_steam_executable_uses_macos_location(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(availability.sys, "platform", "darwin")

    assert availability._find_steam_executable() == Path(
        "/Applications/Steam.app/Contents/MacOS/steam_osx"
    )


def test_setup_snap_steam_environment_adds_paths(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    snap_path = tmp_path / "snap" / "steam"
    snap_path.mkdir(parents=True)
    monkeypatch.setattr(availability, "SNAP_STEAM_PATH", snap_path)
    env: dict[str, str] = {}

    availability._setup_snap_steam_env(env)

    assert env == {
        "STEAM_COMPAT_TOOL_PATHS": str(snap_path),
        "STEAMRUNTIME_PATH": str(snap_path / "ubuntu12_32"),
    }


def test_is_steam_running_finds_matching_process(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake_psutil = SimpleNamespace(
        process_iter=lambda attrs: [SimpleNamespace(info={"name": "steam"})],
        AccessDenied=RuntimeError,
        NoSuchProcess=LookupError,
    )
    monkeypatch.setitem(sys.modules, "psutil", fake_psutil)
    monkeypatch.setattr(availability.sys, "platform", "linux")

    assert availability._is_steam_running() is True


def test_check_steam_available_returns_when_already_running(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        availability, "SNAP_STEAM_PATH", SimpleNamespace(exists=lambda: False)
    )
    monkeypatch.setattr(availability, "_is_steam_running", lambda: True)
    launch = SimpleNamespace(called=False)

    def fail_if_launched(*args: object, **kwargs: object) -> bool:
        launch.called = True
        return False

    monkeypatch.setattr(availability, "_launch_steam", fail_if_launched)

    assert availability.check_steam_available("libs") is True
    assert launch.called is False


def test_check_steam_available_rejects_snap_steam(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(availability.sys, "platform", "linux")
    monkeypatch.setattr(
        availability, "SNAP_STEAM_PATH", SimpleNamespace(exists=lambda: True)
    )
    warnings: list[str] = []
    monkeypatch.setattr(
        availability, "show_snap_steam_warning", lambda: warnings.append("snap")
    )

    assert availability.check_steam_available("libs") is False
    assert warnings == ["snap"]


def test_check_steam_available_warns_when_launch_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        availability, "SNAP_STEAM_PATH", SimpleNamespace(exists=lambda: False)
    )
    monkeypatch.setattr(availability, "_is_steam_running", lambda: False)
    monkeypatch.setattr(availability, "_launch_steam", lambda *args, **kwargs: False)
    warnings: list[str] = []
    monkeypatch.setattr(
        availability, "show_no_steam_warning", lambda: warnings.append("missing")
    )
    statuses: list[str] = []

    assert availability.check_steam_available("libs", statuses.append) is False
    assert warnings == ["missing"]
    assert statuses == ["Steam is not running, attempting to launch..."]


def test_launch_steam_linux_uses_terminal_and_reports_success(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(availability.sys, "platform", "linux")
    monkeypatch.setattr(availability, "_find_steam_executable", lambda: None)
    monkeypatch.setattr(availability.shutil, "which", lambda _: "/usr/bin/xterm")
    launches: list[list[str]] = []
    monkeypatch.setattr(
        availability.subprocess,
        "Popen",
        lambda args, env: launches.append(args),
    )
    monkeypatch.setattr(availability, "_setup_snap_steam_env", lambda env: None)
    monkeypatch.setattr(availability, "sleep", lambda _: None)
    monkeypatch.setattr(availability, "_is_steam_running", lambda: True)
    statuses: list[str] = []

    assert availability._launch_steam("libs", statuses.append) is True
    assert launches == [["gnome-terminal", "--", "steam"]]
    assert statuses == ["Launching Steam via 'steam' command in a terminal..."]
