# Run these from reference/. Each target executes from the repository root,
# where `reference` is importable as a package.
RUN = cd .. && uv run --frozen --only-group reference

.PHONY: generate check check-serve update serve shop

# Routes and types from the profiles. Needs ucp-schema 2.0.0+; see README.
generate:
	$(RUN) python -m reference.build

# The integration test: both transports, with and without the extension.
check: generate
	$(RUN) python -m reference.check

# Start the Business as `make serve` does, on a free port, and run `make shop`
# against it over both transports.
check-serve: generate
	$(RUN) python -m reference.check.serve

# Rewrite transcripts/ after a deliberate wire change, then review git diff.
update: generate
	$(RUN) python -m reference.check --update

# Local development only: the Business on https://localhost:8182.
serve: generate
	$(RUN) python -m reference.business.local

# Shop at the Business started by `make serve`, over MCP. TRANSPORT=rest for REST.
shop:
	$(RUN) python -m reference.platform.client --transport $(or $(TRANSPORT),mcp)
