#!/usr/bin/env python3
"""Command-line interface for DistroMod."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Callable, Dict, List, Optional

from distromod import __version__
from distromod.core import DistroMod
from distromod.utils.logging import logger, setup_logging


class DistroModCLI:
    """CLI handler for DistroMod."""

    def __init__(self) -> None:
        self._distromod: Optional[DistroMod] = None
        self._subparsers: Dict[str, argparse.ArgumentParser] = {}
        self._subparsers_actions: Dict[str, argparse._SubParsersAction] = {}

    @property
    def distromod(self) -> DistroMod:
        if self._distromod is None:
            self._distromod = DistroMod()
        return self._distromod

    # -- entry point ----------------------------------------------------------

    def run(self, args: Optional[List[str]] = None) -> int:
        """Run the CLI with ``args`` (defaults to ``sys.argv[1:]``)."""
        parser = self._build_parser()
        parsed = parser.parse_args(args)

        level = "DEBUG" if getattr(parsed, "debug", False) else (
            "INFO" if getattr(parsed, "verbose", False) else "WARNING"
        )
        setup_logging(level=level)

        if not hasattr(parsed, "func"):
            parser.print_help()
            return 0

        try:
            return parsed.func(parsed) or 0
        except KeyboardInterrupt:
            logger.info("Interrupted by user")
            print("\nCancelled.")
            return 130
        except Exception as exc:  # noqa: BLE001 - top level guard
            logger.error("Fatal error: %s", exc)
            print(f"✗ Error: {exc}")
            return 1

    # -- parser ---------------------------------------------------------------

    def _build_parser(self) -> argparse.ArgumentParser:
        parser = argparse.ArgumentParser(
            prog="distromod",
            description="Linux Desktop Customization Tool",
            formatter_class=argparse.RawDescriptionHelpFormatter,
            epilog="""
Examples:
  distromod status                    Show current desktop configuration
  distromod status --json             Machine-readable status
  distromod doctor                    Diagnose the environment and helper tools
  distromod gtk set Adwaita           Change GTK theme
  distromod icons list                List installed icon themes
  distromod cursor set breeze_cursors Change cursor theme
  distromod cursor set breeze_cursors --size 48
  distromod cursor size 48            Change only the cursor size
  distromod qt set Kvantum            Change the Qt/Kvantum theme (KDE)
  distromod wallpaper set ~/bg.png    Set wallpaper
  distromod font set "Noto Sans" --size 11
  distromod color set BreezeDark      Set colour scheme
  distromod preset export config.json Export current settings
  distromod preset show config.json   Inspect a preset file
  distromod preset import config.json Import a preset
  distromod backup list               List available backups
  distromod backup show <id>          Inspect a backup manifest
  distromod backup restore <id>       Restore from a backup
  distromod backup prune --keep 5     Keep only the 5 newest backups
            """,
        )

        parser.add_argument(
            "--version", action="version", version=f"%(prog)s {__version__}"
        )
        parser.add_argument(
            "-v", "--verbose", action="store_true", help="Show informational messages"
        )
        parser.add_argument(
            "--debug", action="store_true", help="Show debug messages"
        )

        subparsers = parser.add_subparsers(dest="command", help="Available commands")

        # status
        status_parser = subparsers.add_parser(
            "status", help="Show current desktop configuration"
        )
        status_parser.add_argument(
            "--json", action="store_true", help="Emit machine-readable JSON"
        )
        status_parser.set_defaults(func=self.cmd_status)

        # doctor
        doctor_parser = subparsers.add_parser(
            "doctor", help="Diagnose the environment and helper tools"
        )
        doctor_parser.add_argument(
            "--json", action="store_true", help="Emit machine-readable JSON"
        )
        doctor_parser.set_defaults(func=self.cmd_doctor)

        # gtk
        self._subparsers["gtk"] = self._theme_command(
            subparsers, "gtk", "Manage GTK theme and settings", "theme", self.cmd_gtk
        )

        # icons
        self._subparsers["icons"] = self._theme_command(
            subparsers, "icons", "Manage icon theme", "theme", self.cmd_icons,
            allow_list=True,
        )

        # cursor
        cursor_parser = self._theme_command(
            subparsers, "cursor", "Manage cursor theme and size", "theme",
            self.cmd_cursor, allow_list=True,
        )
        cursor_sub = self._subparsers_actions["cursor"]
        cursor_set = cursor_sub.choices["set"]
        cursor_set.add_argument(
            "--size", type=int, help="Cursor size in pixels (16-128)"
        )
        cursor_size = cursor_sub.add_parser("size", help="Show or set the cursor size")
        cursor_size.add_argument(
            "value", nargs="?", type=int, help="New size in pixels (omit to show)"
        )
        self._subparsers["cursor"] = cursor_parser

        # qt (Kvantum) theme
        self._subparsers["qt"] = self._theme_command(
            subparsers, "qt", "Manage the Qt/Kvantum theme", "theme", self.cmd_qt,
            allow_list=True,
        )

        # wallpaper
        wallpaper_parser = subparsers.add_parser("wallpaper", help="Manage wallpaper")
        wallpaper_sub = wallpaper_parser.add_subparsers(dest="wallpaper_command")
        wallpaper_sub.add_parser("current", help="Show current wallpaper")
        wallpaper_set = wallpaper_sub.add_parser("set", help="Set wallpaper")
        wallpaper_set.add_argument("path", help="Path to wallpaper image")
        wallpaper_parser.set_defaults(func=self.cmd_wallpaper)
        self._subparsers["wallpaper"] = wallpaper_parser

        # font
        font_parser = subparsers.add_parser("font", help="Manage fonts")
        font_sub = font_parser.add_subparsers(dest="font_command")
        font_list = font_sub.add_parser("list", help="List available fonts")
        font_list.add_argument(
            "--filter", help="Case-insensitive substring filter"
        )
        font_list.add_argument(
            "--all", action="store_true", help="Show all matching fonts instead of a 20-item sample"
        )
        font_sub.add_parser("current", help="Show current font")
        font_set = font_sub.add_parser("set", help="Set font")
        font_set.add_argument("font", help="Font family name")
        font_set.add_argument("--size", type=int, help="Font size in points")
        font_parser.set_defaults(func=self.cmd_font)
        self._subparsers["font"] = font_parser

        # color scheme
        self._subparsers["color"] = self._theme_command(
            subparsers, "color", "Manage colour scheme", "scheme", self.cmd_color,
            allow_list=True,
        )

        # preset
        preset_parser = subparsers.add_parser("preset", help="Manage presets")
        preset_sub = preset_parser.add_subparsers(dest="preset_command")
        preset_export = preset_sub.add_parser("export", help="Export current configuration")
        preset_export.add_argument("output", help="Output file path")
        preset_show = preset_sub.add_parser("show", help="Inspect a preset file")
        preset_show.add_argument("input", help="Input file path")
        preset_show.add_argument(
            "--json", action="store_true", help="Emit machine-readable JSON"
        )
        preset_import = preset_sub.add_parser("import", help="Import preset")
        preset_import.add_argument("input", help="Input file path")
        preset_import.add_argument(
            "--force", action="store_true", help="Apply without confirmation"
        )
        preset_parser.set_defaults(func=self.cmd_preset)
        self._subparsers["preset"] = preset_parser

        # backup
        backup_parser = subparsers.add_parser("backup", help="Manage backups")
        backup_sub = backup_parser.add_subparsers(dest="backup_command")
        backup_sub.add_parser("list", help="List available backups")
        backup_show = backup_sub.add_parser("show", help="Inspect a backup manifest")
        backup_show.add_argument("backup_id", help="Backup ID")
        backup_show.add_argument(
            "--json", action="store_true", help="Emit machine-readable JSON"
        )
        backup_restore = backup_sub.add_parser("restore", help="Restore from backup")
        backup_restore.add_argument("backup_id", help="Backup ID")
        backup_delete = backup_sub.add_parser("delete", help="Delete a backup")
        backup_delete.add_argument("backup_id", help="Backup ID")
        backup_prune = backup_sub.add_parser("prune", help="Remove older backups")
        backup_prune.add_argument(
            "--keep", type=int, default=10, help="Number of newest backups to keep (default: 10)"
        )
        backup_parser.set_defaults(func=self.cmd_backup)
        self._subparsers["backup"] = backup_parser

        return parser

    def _theme_command(
        self,
        subparsers,
        name: str,
        help_text: str,
        arg_name: str,
        handler,
        allow_list: bool = False,
    ) -> argparse.ArgumentParser:
        parser = subparsers.add_parser(name, help=help_text)
        sub = parser.add_subparsers(dest=f"{name}_command")
        if allow_list or name == "gtk":
            list_parser = sub.add_parser("list", help="List available themes")
            list_parser.add_argument(
                "--filter", help="Case-insensitive substring filter"
            )
        sub.add_parser("current", help="Show current selection")
        set_parser = sub.add_parser("set", help="Set the theme")
        set_parser.add_argument(arg_name, help="Theme name")
        parser.set_defaults(func=handler)
        self._subparsers_actions[name] = sub
        return parser

    # -- helpers --------------------------------------------------------------

    def _sub_required(self, name: str, command: Optional[str]) -> bool:
        """Print subcommand help when none was supplied. Returns True if handled."""
        if command:
            return False
        parser = self._subparsers.get(name)
        if parser is not None:
            parser.print_help()
        return True

    def _require_feature(self, feature: str, message: str) -> Optional[object]:
        adapter = self.distromod.get_adapter()
        if not adapter or feature not in adapter.get_supported_features():
            print(f"Error: {message}")
            return None
        return adapter

    @staticmethod
    def _filter_items(items: List[str], pattern: Optional[str]) -> List[str]:
        if not pattern:
            return items
        needle = pattern.lower()
        return [item for item in items if needle in item.lower()]

    def _dispatch_theme_cmd(
        self,
        args: argparse.Namespace,
        *,
        cmd_name: str,
        feature: str,
        label: str,
        list_fn: Callable[[], List[str]],
        get_fn: Callable[[], str],
        set_fn: Callable[[str], None],
        arg_attr: str = "theme",
    ) -> int:
        action = getattr(args, f"{cmd_name}_command", None)
        if self._sub_required(cmd_name, action):
            return 2
        if self._require_feature(feature, f"{label} customization not supported on this environment.") is None:
            return 1

        if action == "list":
            items = self._filter_items(list_fn(), getattr(args, "filter", None))
            print(f"\nAvailable {label}s:")
            for item in items:
                print(f"  • {item}")
            if not items:
                print("  (none found)")
            return 0
        if action == "current":
            print(f"Current {label}: {get_fn()}")
            return 0
        if action == "set":
            value = getattr(args, arg_attr)
            print(f"Setting {label.lower()} to: {value}")
            set_fn(value)
            print(f"✓ {label} updated successfully")
            return 0
        return 0

    # -- commands -------------------------------------------------------------

    def cmd_status(self, args: argparse.Namespace) -> int:
        if getattr(args, "json", False):
            data = self.distromod.status()
            data["version"] = __version__
            print(json.dumps(data, indent=2, sort_keys=True))
            return 0 if data.get("adapter") else 1

        print("\n=== DistroMod Status ===")
        print(f"Version: {__version__}")
        print(f"\nDesktop Environment: {self.distromod.get_desktop_environment()}")
        print(f"Desktop Session: {self.distromod.get_session()}")

        adapter = self.distromod.get_adapter()
        if not adapter:
            print("\nStatus: No supported desktop environment detected.")
            print(
                "DistroMod works best with: GNOME, KDE Plasma, COSMIC, Deepin, "
                "Budgie, Pantheon, Hyprland, Sway, niri, Wayfire, i3, Openbox, "
                "XFCE, Cinnamon, MATE, LXQt, LXDE, or a plain X11/Wayland session."
            )
            return 1

        print(f"Adapter: {adapter.display_name} ({adapter.name})")
        print("\nSupported Features:")
        for feature in adapter.get_supported_features():
            print(f"  ✓ {feature}")

        print("\nCurrent Configuration:")
        config = adapter.get_current_config()
        if not config:
            print("  (none)")
        for key, value in config.items():
            print(f"  {key}: {value}")

        return 0

    def cmd_doctor(self, args: argparse.Namespace) -> int:
        data = self.distromod.doctor()
        if getattr(args, "json", False):
            print(json.dumps(data, indent=2, sort_keys=True))
            return 0

        print("\n=== DistroMod Doctor ===")
        print(f"Desktop Environment: {data['desktop_environment']}")
        print(f"Desktop Session: {data['session']}")
        print(f"XDG_CURRENT_DESKTOP: {data['xdg_current_desktop'] or '(unset)'}")
        print(f"DESKTOP_SESSION: {data['desktop_session'] or '(unset)'}")
        print(f"Selected Adapter: {data['adapter_name'] or '(none)'}")

        print("\nHelper Tools:")
        for tool, present in data["tools"].items():
            print(f"  {'✓' if present else '✗'} {tool}")

        print("\nKnown Adapters:")
        for entry in data["adapters"]:
            mark = "✓" if entry["available"] else "·"
            detail = ""
            if entry["available"] and entry["features"]:
                detail = f" [{', '.join(entry['features'])}]"
            print(f"  {mark} {entry['display_name']} ({entry['name']}){detail}")

        return 0

    def cmd_gtk(self, args: argparse.Namespace) -> int:
        return self._dispatch_theme_cmd(
            args,
            cmd_name="gtk",
            feature="gtk_theme",
            label="GTK Theme",
            list_fn=self.distromod.list_gtk_themes,
            get_fn=self.distromod.get_gtk_theme,
            set_fn=self.distromod.set_gtk_theme,
        )

    def cmd_icons(self, args: argparse.Namespace) -> int:
        return self._dispatch_theme_cmd(
            args,
            cmd_name="icons",
            feature="icon_theme",
            label="Icon Theme",
            list_fn=self.distromod.list_icon_themes,
            get_fn=self.distromod.get_icon_theme,
            set_fn=self.distromod.set_icon_theme,
        )

    def cmd_cursor(self, args: argparse.Namespace) -> int:
        if self._sub_required("cursor", getattr(args, "cursor_command", None)):
            return 2

        if args.cursor_command == "size":
            adapter = self.distromod.get_adapter()
            if not adapter or "cursor_size" not in adapter.get_supported_features():
                print("Error: Cursor size customization not supported on this environment.")
                return 1
            if args.value is None:
                print(f"Current Cursor Size: {self.distromod.get_cursor_size()}")
                return 0
            print(f"Setting cursor size to: {args.value}")
            self.distromod.set_cursor_size(args.value)
            print("✓ Cursor size updated successfully")
            return 0

        if self._require_feature("cursor_theme", "Cursor theme customization not supported on this environment.") is None:
            return 1

        if args.cursor_command == "list":
            themes = self._filter_items(
                self.distromod.list_cursor_themes(), getattr(args, "filter", None)
            )
            print("\nAvailable Cursor Themes:")
            for theme in themes:
                print(f"  • {theme}")
            if not themes:
                print("  (none found)")
            return 0
        if args.cursor_command == "current":
            print(f"Current Cursor Theme: {self.distromod.get_cursor_theme()}")
            return 0
        if args.cursor_command == "set":
            print(f"Setting cursor theme to: {args.theme}")
            self.distromod.set_cursor_theme(args.theme, getattr(args, "size", None))
            print("✓ Cursor theme updated successfully")
            return 0
        return 0

    def cmd_qt(self, args: argparse.Namespace) -> int:
        return self._dispatch_theme_cmd(
            args,
            cmd_name="qt",
            feature="qt_theme",
            label="Qt/Kvantum Theme",
            list_fn=self.distromod.list_qt_themes,
            get_fn=self.distromod.get_qt_theme,
            set_fn=self.distromod.set_qt_theme,
        )

    def cmd_wallpaper(self, args: argparse.Namespace) -> int:
        if self._sub_required("wallpaper", getattr(args, "wallpaper_command", None)):
            return 2
        if self._require_feature("wallpaper", "Wallpaper customization not supported on this environment.") is None:
            return 1

        if args.wallpaper_command == "current":
            print(f"Current Wallpaper: {self.distromod.get_wallpaper()}")
            return 0
        if args.wallpaper_command == "set":
            print(f"Setting wallpaper to: {args.path}")
            self.distromod.set_wallpaper(args.path)
            print("✓ Wallpaper updated successfully")
            return 0
        return 0

    def cmd_font(self, args: argparse.Namespace) -> int:
        if self._sub_required("font", getattr(args, "font_command", None)):
            return 2
        if self._require_feature("font", "Font customization not supported on this environment.") is None:
            return 1

        if args.font_command == "list":
            pattern = getattr(args, "filter", None)
            show_all = getattr(args, "all", False) or bool(pattern)
            fonts = self._filter_items(self.distromod.list_fonts(), pattern)
            if show_all:
                print("\nAvailable Fonts:")
                for font in fonts:
                    print(f"  • {font}")
                if not fonts:
                    print("  (none found)")
            else:
                print("\nAvailable Fonts (sample):")
                for font in fonts[:20]:
                    print(f"  • {font}")
                if len(fonts) > 20:
                    print(f"  ... and {len(fonts) - 20} more (use --all to list all)")
            return 0
        if args.font_command == "current":
            print(f"Current Font: {self.distromod.get_font()}")
            return 0
        if args.font_command == "set":
            print(f"Setting font to: {args.font}")
            self.distromod.set_font(args.font, args.size)
            print("✓ Font updated successfully")
            return 0
        return 0

    def cmd_color(self, args: argparse.Namespace) -> int:
        return self._dispatch_theme_cmd(
            args,
            cmd_name="color",
            feature="color_scheme",
            label="Colour Scheme",
            list_fn=self.distromod.list_color_schemes,
            get_fn=self.distromod.get_color_scheme,
            set_fn=self.distromod.set_color_scheme,
            arg_attr="scheme",
        )

    def cmd_preset(self, args: argparse.Namespace) -> int:
        if self._sub_required("preset", getattr(args, "preset_command", None)):
            return 2

        if args.preset_command == "export":
            print(f"Exporting current configuration to: {args.output}")
            self.distromod.export_preset(args.output)
            print(f"✓ Preset exported to {args.output}")
            return 0
        if args.preset_command == "show":
            config = self.distromod.import_preset(args.input)
            if getattr(args, "json", False):
                print(json.dumps(config, indent=2, sort_keys=True))
                return 0
            print(f"\nPreset ({args.input}):")
            for key, value in config.items():
                print(f"  {key}: {value}")
            return 0
        if args.preset_command == "import":
            print(f"Importing preset from: {args.input}")
            config = self.distromod.import_preset(args.input)
            print("\nPreset contains:")
            for key, value in config.items():
                print(f"  {key}: {value}")

            if not args.force:
                try:
                    confirm = input("\nApply these settings? (y/n): ")
                except EOFError:
                    confirm = "n"
                if confirm.strip().lower() not in ("y", "yes"):
                    print("Cancelled.")
                    return 0

            self.distromod.apply_preset(args.input)
            print("✓ Preset applied successfully")
            return 0
        return 0

    def cmd_backup(self, args: argparse.Namespace) -> int:
        if self._sub_required("backup", getattr(args, "backup_command", None)):
            return 2

        if args.backup_command == "list":
            backups = self.distromod.list_backups()
            if not backups:
                print("No backups available.")
                return 0
            print("\nAvailable Backups:")
            for backup in backups:
                print(
                    f"  {backup['id']}: {backup['timestamp']} "
                    f"({backup['files']} files)"
                )
            return 0
        if args.backup_command == "show":
            manifest = self.distromod.get_backup(args.backup_id)
            if manifest is None:
                print(f"Error: Backup not found: {args.backup_id}")
                return 1
            if getattr(args, "json", False):
                print(json.dumps(manifest, indent=2, sort_keys=True))
                return 0
            print(f"\nBackup {manifest.get('id', args.backup_id)} ({manifest.get('timestamp', '')}):")
            for entry in manifest.get("files", []):
                print(f"  • {entry.get('original')} -> {entry.get('stored')}")
            return 0
        if args.backup_command == "restore":
            print(f"Restoring from backup: {args.backup_id}")
            self.distromod.restore_backup(args.backup_id)
            print("✓ Backup restored successfully")
            return 0
        if args.backup_command == "delete":
            print(f"Deleting backup: {args.backup_id}")
            self.distromod.delete_backup(args.backup_id)
            print("✓ Backup deleted successfully")
            return 0
        if args.backup_command == "prune":
            removed = self.distromod.prune_backups(keep=args.keep)
            print(f"✓ Removed {removed} old backup(s) (kept {args.keep})")
            return 0
        return 0


def main(argv: Optional[List[str]] = None) -> int:
    """Main entry point."""
    return DistroModCLI().run(argv)


if __name__ == "__main__":
    sys.exit(main())
