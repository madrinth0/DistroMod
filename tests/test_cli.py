"""Tests for the command-line interface."""

from __future__ import annotations

import pytest

from distromod.cli import main


def test_version_exits_zero(capsys):
    with pytest.raises(SystemExit) as excinfo:
        main(["--version"])
    assert excinfo.value.code == 0
    assert "distromod" in capsys.readouterr().out


def test_help_exits_zero(capsys):
    with pytest.raises(SystemExit) as excinfo:
        main(["--help"])
    assert excinfo.value.code == 0
    assert "Linux Desktop Customization Tool" in capsys.readouterr().out


def test_status_without_adapter(clean_desktop_env, capsys):
    code = main(["status"])
    assert code == 1
    out = capsys.readouterr().out
    assert "No supported desktop environment" in out


def test_subcommand_help(clean_desktop_env, capsys):
    # ``gtk`` with no action prints its own help and returns 2.
    code = main(["gtk"])
    assert code == 2
    assert "usage:" in capsys.readouterr().out.lower()


def test_preset_show_and_json(tmp_path, clean_desktop_env, capsys):
    import json

    preset_file = tmp_path / "demo.json"
    preset_file.write_text(
        json.dumps({"config": {"gtk_theme": "Adwaita", "cursor_size": 32, "qt_theme": "Kvantum"}})
    )
    assert main(["preset", "show", str(preset_file)]) == 0
    out = capsys.readouterr().out
    assert "gtk_theme: Adwaita" in out
    assert "cursor_size: 32" in out

    assert main(["preset", "show", str(preset_file), "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data == {"gtk_theme": "Adwaita", "cursor_size": "32", "qt_theme": "Kvantum"}


def test_backup_show_and_prune(tmp_home, clean_desktop_env, capsys):
    import json
    from distromod.backup import BackupManager

    cfg = tmp_home / ".config" / "gtk-3.0" / "settings.ini"
    cfg.parent.mkdir(parents=True)
    cfg.write_text("[Settings]\ngtk-theme-name=Adwaita\n")

    manager = BackupManager()
    ids = []
    for i in range(3):
        cfg.write_text(f"[Settings]\ngtk-theme-name=Theme{i}\n")
        ids.append(manager.create_backup([cfg]))

    assert main(["backup", "show", ids[-1], "--json"]) == 0
    manifest = json.loads(capsys.readouterr().out)
    assert manifest["id"] == ids[-1]
    assert len(manifest["files"]) == 1

    assert main(["backup", "prune", "--keep", "1"]) == 0
    assert "Removed 2 old backup(s)" in capsys.readouterr().out
    assert len(manager.list_backups()) == 1


def test_gtk_list_filter_and_font_list_all(tmp_home, clean_desktop_env, monkeypatch, capsys):
    monkeypatch.setenv("XDG_CURRENT_DESKTOP", "Hyprland")
    monkeypatch.setenv("HYPRLAND_INSTANCE_SIGNATURE", "test-sig")
    monkeypatch.setenv("XDG_DATA_DIRS", str(tmp_home / ".local" / "share"))

    themes_dir = tmp_home / ".local" / "share" / "themes"
    for name in ("Adwaita-Dark", "Breeze", "Catppuccin-Mocha"):
        (themes_dir / name / "gtk-3.0").mkdir(parents=True)

    assert main(["gtk", "list", "--filter", "dark"]) == 0
    out = capsys.readouterr().out
    assert "Adwaita-Dark" in out
    assert "Breeze" not in out

    # Mock list_fonts with >20 fonts to test --all and --filter
    from distromod.adapters.hyprland import HyprlandAdapter

    monkeypatch.setattr(HyprlandAdapter, "list_fonts", lambda self: [f"Font{i:02d}" for i in range(25)])
    assert main(["font", "list"]) == 0
    out = capsys.readouterr().out
    assert "and 5 more" in out

    assert main(["font", "list", "--all"]) == 0
    out = capsys.readouterr().out
    assert "Font24" in out
