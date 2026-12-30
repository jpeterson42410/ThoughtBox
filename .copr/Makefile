.PHONY: srpm

outdir ?= .
spec ?= thoughtbox.spec

srpm:
	@set -eu; \
	UPSTREAM=$$(awk '/^%global[[:space:]]+upstream_name[[:space:]]+/ {print $$3; exit}' "$(spec)"); \
	NAME=$$(awk '/^Name:/ {print $$2; exit}' "$(spec)"); \
	VERSION=$$(awk '/^Version:/ {print $$2; exit}' "$(spec)"); \
	PREFIX="$${UPSTREAM:-$$NAME}-$${VERSION}"; \
	TARBALL="$${PREFIX}.tar.gz"; \
	OUTDIR=$$(mkdir -p "$(outdir)" && cd "$(outdir)" && pwd); \
	TMPDIR=$$(mktemp -d); \
	trap 'rm -rf "$$TMPDIR"' EXIT; \
	if [ -d .git ] && command -v git >/dev/null 2>&1; then \
		git -c safe.directory='*' archive --format=tar.gz --prefix="$${PREFIX}/" HEAD -o "$$TMPDIR/$${TARBALL}"; \
	else \
		tar --exclude=.git --exclude=dist --exclude=__pycache__ --exclude='*.pyc' \
			--transform="s,^\.,$${PREFIX}," -czf "$$TMPDIR/$${TARBALL}" .; \
	fi; \
	chmod 0644 "$$TMPDIR/$${TARBALL}"; \
	rpmbuild -bs \
		--define "_sourcedir $$TMPDIR" \
		--define "_tmppath $$TMPDIR" \
		--define "_srcrpmdir $$OUTDIR" \
		"$(spec)"
