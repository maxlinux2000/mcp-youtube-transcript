#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 <autor / author>
#
# Installer for Linux and macOS: picks the right one and passes the options on
# (--home FOLDER, --service, --no-service, --uninstall, -y). On Windows use install.bat / install.ps1.
dir="$(cd "$(dirname "$0")" && pwd)"
case "$(uname -s)" in
  Linux)  exec bash "$dir/install-linux.sh" "$@" ;;
  Darwin) exec bash "$dir/install-macos.sh" "$@" ;;
  *)
    echo "Error: unsupported system / sistema no soportado: $(uname -s). Windows: install.bat" >&2
    exit 1 ;;
esac
