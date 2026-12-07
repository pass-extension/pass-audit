# pass extensions - Password Store Extensions (https://pass-extension.org)
# Copyright (C) 2018-2026 Alexandre Pujol <alexandre@pujol.io>
# SPDX-License-Identifier: GPL-3.0-or-later

PYTHON ?= python3
DESTDIR ?= /
PREFIX ?= /usr
EXTDIR ?= $(PREFIX)/lib/password-store/extensions
BUILD ?= .build
PKGDEST ?= $(CURDIR)/.pkg
PKGNAME := pass-audit
DEBNAME := pass-extension-audit

all: build

build:
	@$(PYTHON) -m build --wheel --no-isolation --outdir $(BUILD)

man:
	@pandoc -t man -s -o share/man/man1/$(PKGNAME).1 share/man/man1/$(PKGNAME).md

install:
	@$(PYTHON) -m installer --destdir="$(DESTDIR)" $(BUILD)/*.whl
	@install -Dm0755 pass_audit/audit.bash "$(DESTDIR)/$(EXTDIR)/audit.bash"
	@install -Dm0644 -t "$(DESTDIR)/$(PREFIX)/share/man/man1" share/man/man1/$(PKGNAME).1
	@install -Dm0644 -t "$(DESTDIR)/$(PREFIX)/share/bash-completion/completions" share/bash-completion/completions/$(PKGNAME)
	@install -Dm0644 -t "$(DESTDIR)/$(PREFIX)/share/zsh/site-functions" share/zsh/site-functions/_$(PKGNAME)

local:
	@$(PYTHON) -m pip install --user --break-system-packages .
	@store="$${PASSWORD_STORE_DIR:-$$HOME/.password-store}"; \
		install -Dm0700 pass_audit/audit.bash "$${PASSWORD_STORE_EXTENSIONS_DIR:-$$store/.extensions}/audit.bash"
	@echo "Set PASSWORD_STORE_ENABLE_EXTENSIONS=true to enable it."

build-dpkg:
	@mkdir -p $(PKGDEST)
	@dpkg-buildpackage -b -d --no-sign
	@lintian --color always --display-info --pedantic --tag-display-limit 0 || true
	@mv ../$(DEBNAME)_*.deb $(PKGDEST)/

tests:
	@uv run pytest --cov=pass_audit --cov-report=term --cov-report=html

lint:
	@shellcheck --shell=bash pass_audit/audit.bash
	@uv run ruff check pass_audit share tests

security:
	@uv run bandit --ini .bandit -r pass_audit tests share

clean:
	@rm -rf .coverage .pybuild .pytest_cache .ruff_cache build $(BUILD) dist \
		*.egg-info htmlcov debian/.debhelper debian/debhelper* \
		debian/*.debhelper debian/$(DEBNAME)/ debian/*.substvars \
		debian/files tests/assets/gnupg/random_seed

.PHONY: all build man install local build-dpkg tests lint security clean
