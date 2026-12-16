# Pixel Deck.
#
# `make release` writes the files of a GitHub release into dist/release/:
# the zip that gets installed, VERSION, SHA256SUMS and the three install
# scripts (devtools/release.py has the details; SPECIFICATION.md, 11.6).
#
# `make install` builds the release and then installs Pixel Deck for the
# current user from dist/release/, the same way a downloaded release is
# installed. Run it again to update.
#
# `make run` starts Pixel Deck from this folder, without installing it.
#
# The targets work on Linux and on Windows. Windows needs GNU Make (for
# example, `winget install ezwinports.make`), Git, and Python with the `py`
# launcher. To use a different Python, set PYTHON, as in
# `make release PYTHON=python3.12`.

# PowerShell is called by its full path, as the installers call Windows'
# own programs, so that a powershell.exe in the current folder is never run.
ifeq ($(OS),Windows_NT)
PYTHON ?= py -3
WINDIR_ := $(subst \,/,$(or $(SystemRoot),$(SYSTEMROOT),C:\Windows))
INSTALL = "$(WINDIR_)/System32/WindowsPowerShell/v1.0/powershell.exe" -NoProfile -ExecutionPolicy Bypass -File dist/release/install.ps1
else
PYTHON ?= python3
INSTALL = sh dist/release/install.sh
endif

.PHONY: release install run
release:
	$(PYTHON) devtools/release.py

install: release
	$(INSTALL)

run:
	$(PYTHON) -m pixeldeck
