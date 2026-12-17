# Makefile for Schema Development Environment

.PHONY: all help up down shell validate grammar grammar.local validate.local test.local gate.local provenance pledge release verify-release verify-release-strict test mutation-test mutation-test.changed repo.init infra.deps infra.coverage infra.clean fmt lint check typecheck build

# Default to showing help
all: help

# =============================================================================
# Container Lifecycle Management
# =============================================================================

up:
	@echo "--- Starting development environment in the background ---"
	@docker compose up -d builder

down:
	@echo "--- Stopping development environment ---"
	@docker compose down -v

shell:
	@echo "--- Opening a shell into the running builder container ---"
	@docker compose exec builder bash

build:
	@echo "--- Building Docker images ---"
	@docker compose build

# =============================================================================
# Main Development Tasks
# =============================================================================

validate: grammar
	@echo "--- Validating all schemas against the meta-schema ---"
	@docker compose exec builder python tools/compiler.py validate

# The atom grammar closes what index.yaml cannot: the instance form of Shape
# and Role, and the constraints that cross primitive boundaries. The self-test
# runs first on purpose — a gate nobody has shown capable of failing is not a
# gate. See proposals/atom-grammar/README.md.
grammar:
	@echo "--- Atom grammar: self-test ---"
	@docker compose exec builder python proposals/atom-grammar/check_grammar.py --self-test --node-name-grammar 2
	@echo "--- Node-name grammar: vectors, binding, V1 regression, Go and Rust parity ---"
	@docker compose exec builder python proposals/atom-grammar/check_name_vectors.py
	@echo "--- Atom grammar: live compositions ---"
	@docker compose exec builder sh -c \
	  'python proposals/atom-grammar/check_grammar.py --node-name-grammar 2 schemas/examples/*.yaml \
	     $$(ls schemas/domain/*.yaml 2>/dev/null)'

# =============================================================================
# Container-free gate — what CI runs
# =============================================================================
# The docker targets above and these must stay equivalent. CI calls
# validate.local, so the gate has ONE definition rather than one here and a
# second one copied into the workflow YAML.

# Every composition this repository ships. Wildcards, not a fixed list, so a
# new composition is gated the moment it lands. Both directories matter:
# examples/ holds the demonstrations, domain/ holds the real domain objects —
# and domain/ is where the richest ones live (cic-compute's compute-resource).
GRAMMAR_COMPOSITIONS := $(wildcard schemas/examples/*.yaml) $(wildcard schemas/domain/*.yaml)

grammar.local:
	@echo "--- Access policy grammar: vectors, rules, schema sync, seeded faults ---"
	@python3 proposals/atom-grammar/check_access_vectors.py
	@python3 proposals/atom-grammar/check_access_vectors.py --self-test
	@echo "--- Atom grammar: self-test ---"
	@python3 proposals/atom-grammar/check_grammar.py --self-test --node-name-grammar 2
	@echo "--- Atom grammar: live compositions ---"
	@python3 proposals/atom-grammar/check_grammar.py --node-name-grammar 2 $(GRAMMAR_COMPOSITIONS)
	@echo "--- Node-name grammar: vectors, binding, V1 regression, Go and Rust parity ---"
	@python3 proposals/atom-grammar/check_name_vectors.py
	@python3 proposals/atom-grammar/check_name_vectors.py --self-test

# Does this tree still match the upstream tags its dependency.yaml claims?
# NOT a prerequisite of validate — see the note in tools/check_provenance.py:
# base-repo's imported_paths lists files every repo must customise, so
# enforcing all of them would be wrong. --require names the ones where a
# faithful copy is the actual contract.
# This repository is the SOURCE of the primitive set, not a consumer of it, so
# it has no pinned copy to enforce — report only. A consuming repository
# overrides this with: PROVENANCE_ARGS := --require cic-primitives
PROVENANCE_ARGS ?= --report-only

provenance:
	@echo "--- Provenance: imported paths vs their declared tags ---"
	@python3 tools/check_provenance.py $(PROVENANCE_ARGS)

# The threshold is a ratchet, set at what the suite actually reaches today. It
# exists so coverage cannot quietly fall while the suite still reports success;
# raise it when the number rises, never lower it to make a change fit.
COVERAGE_MIN ?= 88

test.local:
	@echo "--- pytest (compiler infrastructure), coverage floor $(COVERAGE_MIN)% ---"
	@python3 -m pytest tests/ -q --cov=tools --cov-report=term-missing:skip-covered \
	  --cov-fail-under=$(COVERAGE_MIN)

validate.local: grammar.local
	@echo "--- Validating all schemas against the meta-schema ---"
	@python3 tools/compiler.py validate

# The T3 time-stamp record gates: both self-tests, the recorded outputs reproduced byte for byte, and the checksums. The
# checker itself exits 1 while T3 is NOT_PREPARED; that exit is expected here and its output must equal the recorded one.
T3_DIR := docs/evidence/time-execution-prereq
# The state of the second time stamp the tree must be in. The recorded readiness output lives in a directory the sender binds to the reviewed commit
# (docs/evidence/time-execution-prereq/results), so it cannot be rewritten when the GO record arrives: its line for this state is NOT compared, this variable pins it instead.
T3_SECOND_STATE := PASSED_CHECK_RECORDED

t3.local:
	@echo "--- T3 record gates: self-tests and recorded evidence ---"
	@cd $(T3_DIR) && sha256sum -c --quiet SHA256SUMS
	@cd $(T3_DIR) && out=$$(mktemp) && { python3 check_t3_readiness.py --doc ../../en/T3-EXECUTION-PREREQUISITES.md > $$out; test $$? -eq 1; } && grep -qx "T3 second time stamp: $(T3_SECOND_STATE)" $$out && a=$$(mktemp) && b=$$(mktemp) && sed '/^T3 second time stamp: /d' results/check_t3_readiness.txt > $$a && sed '/^T3 second time stamp: /d' $$out > $$b && diff $$a $$b
	@cd $(T3_DIR) && out=$$(mktemp) && python3 selftest_t3_readiness.py > $$out && diff results/selftest-t3-readiness-output.txt $$out
	@cd $(T3_DIR) && out=$$(mktemp) && python3 selftest_second_stamp.py > $$out && diff results/selftest-second-stamp-output.txt $$out
	@cd $(T3_DIR)/../time-second-stamp && sha256sum -c --quiet SHA256SUMS
	@cd $(T3_DIR)/../time-second-stamp-policy-2026-12-15 && sha256sum -c --quiet SHA256SUMS
	@cd $(T3_DIR)/../time-second-stamp && out=$$(mktemp) && python3 selftest_second_sender.py > $$out && diff results/selftest-second-sender-output.txt $$out

# Slow (every mutant runs the self-test), so a CI job of its own. Fails on any survivor or a changed count.
t3.mutate:
	@echo "--- T3 second-stamp gate: mutation check ---"
	@cd $(T3_DIR) && out=$$(mktemp) && python3 mutate_second_stamp.py $(MUTATE_ARGS) > $$out; rc=$$?; cat $$out; test $$rc -eq 0 && diff results/mutate-second-stamp-output.txt $$out

t3.mutate.sender:
	@echo "--- T3 sender and offline check: mutation check ---"
	@cd $(T3_DIR)/../time-second-stamp && out=$$(mktemp) && python3 mutate_second_sender.py $(MUTATE_ARGS) > $$out; rc=$$?; cat $$out; test $$rc -eq 0 && diff results/mutate-second-sender-output.txt $$out

# A part of a mutation check (CI runs the parts side by side): make t3.mutate.shard SHARD=0/4 OUT=/abs/shard-0.json
# The parts are judged together by: make t3.mutate MUTATE_ARGS="--merge /abs/dir" (refuses unless every mutant ran exactly once).
t3.mutate.shard:
	@cd $(T3_DIR) && python3 mutate_second_stamp.py --shard $(SHARD) --out $(OUT)

t3.mutate.sender.shard:
	@cd $(T3_DIR)/../time-second-stamp && python3 mutate_second_sender.py --shard $(SHARD) --out $(OUT)

# What CI runs. Everything a gate can decide without Vault credentials.
gate.local: validate.local test.local provenance t3.local

pledge:
	@echo "--- Developer commitment: validity + createdBy signed by Vault ---"
	@docker compose exec builder python tools/compiler.py pledge

# The grammar gate runs INSIDE compiler.py release, not here: a step only the
# Makefile performs is bypassed by calling the tool directly.
release:
	@echo "--- Building and signing release schemas ---"
	@docker compose exec builder python tools/compiler.py release

verify-release:
	@if [ -z "$(FILE)" ]; then echo "Usage: make verify-release FILE=release/<name>-vX.Y.Z.yaml [STRICT=1] [TRUST_ROOT=path/to/root.pem]"; exit 1; fi
	@docker compose exec builder python tools/compiler.py verify-release $(FILE) \
	  $(if $(STRICT),--strict,) $(if $(TRUST_ROOT),--trust-root $(TRUST_ROOT),)

verify-release-strict:
	@if [ -z "$(FILE)" ]; then echo "Usage: make verify-release-strict FILE=release/<name>-vX.Y.Z.yaml"; exit 1; fi
	@docker compose exec builder python tools/compiler.py verify-release $(FILE) --strict

test:
	@echo "--- Running pytest for the compiler infrastructure ---"
	@docker compose exec builder python -m pytest --cov=tools.compiler --cov-report=term-missing tests/

# The full run is NOT in the CI gate: 990 mutants over compiler.py take ~25
# minutes, and a gate slow enough to be skipped is worse than none.
#
# mutation-test.changed is the one that can live in CI. mutmut's
# --use-patch-file mutates only lines a patch adds or changes, so the cost
# scales with the diff instead of the repository. A ten-line change is seconds.
#
#   make mutation-test.changed                  # vs origin/main
#   make mutation-test.changed BASE=HEAD~1      # vs the previous commit
BASE ?= origin/main

mutation-test.changed:
	@echo "--- Mutation testing the diff against $(BASE) ---"
	@git diff --unified=0 $(BASE)...HEAD -- 'tools/*.py' > /tmp/mutmut-changed.patch
	@if [ ! -s /tmp/mutmut-changed.patch ]; then \
	  echo "  no Python changes under tools/ — nothing to mutate"; exit 0; fi
	@echo "  changed hunks: $$(grep -c '^@@' /tmp/mutmut-changed.patch)"
	@docker compose exec -T builder mutmut run \
	  --use-patch-file=/tmp/mutmut-changed.patch || true
	@docker compose exec -T builder mutmut results

mutation-test:
	@echo "--- Running mutation tests (mutmut) ---"
	@docker compose exec builder mutmut run
	@docker compose exec builder mutmut results

fmt:
	@echo "--- Formatting Python code with Black and Isort ---"
	@docker compose exec builder python -m black .
	@docker compose exec builder python -m isort .

lint:
	@echo "--- Linting Python code with Ruff ---"
	@docker compose exec builder python -m ruff check .
	@echo "--- Linting YAML files with yamllint ---"
	@docker compose exec builder python -m yamllint .

typecheck:
	@echo "--- Running static type checking with MyPy ---"
	@docker compose exec builder python -m mypy .

check: fmt lint typecheck
	@echo "--- Running all code quality checks (format, lint, typecheck) ---"

# =============================================================================
# Repository Setup
# =============================================================================

repo.init:
	@echo "--- Initializing repository hooks ---"
	@sh tools/init-hooks.sh

# =============================================================================
# Infrastructure & Maintenance Tasks
# =============================================================================

infra.deps:
	@echo "--- Initializing Python dependencies into ./p_venv cache ---"
	@docker compose run --rm setup

infra.coverage:
	@echo "--- Generating HTML coverage report ---"
	@docker compose exec builder python -m pytest --cov=tools.compiler --cov-report=html
	@echo "HTML coverage report generated in ./htmlcov/index.html"

infra.clean:
	@echo "--- Cleaning up all generated files and caches ---"
	@docker compose down -v --remove-orphans
	@rm -rf ./p_venv
	@rm -f ./requirements.txt
	@rm -rf ./htmlcov

# =============================================================================
# Help
# =============================================================================

help:
	@echo "Usage: make [target]"
	@echo ""
	@echo "Container Lifecycle:"
	@echo "  up            Start the development container in the background."
	@echo "  down          Stop and remove the development container."
	@echo "  shell         Open an interactive shell into the running container."
	@echo "  build         Build Docker images."
	@echo ""
	@echo "Main Tasks:"
	@echo "  validate      Run fast, offline validation of all schemas."
	@echo "  pledge        Generate a signed developer commitment (validity + createdBy) to commitment.yaml."
	@echo "  release       Build, checksum, and sign all non-dev schemas (requires Vault + commitment.yaml)."
	@echo "  verify-release FILE=<path>  Verify a PrimitiveRelease bundle (content_hash + meta_hash)."
	@echo "  test          Run pytest for the compiler infrastructure code."
	@echo "  mutation-test Run mutmut mutation tests against tools/compiler.py."
	@echo "  fmt           Format Python code with Black and Isort."
	@echo "  lint          Lint Python code with Ruff and YAML files with yamllint."
	@echo "  typecheck     Run static type checking with MyPy."
	@echo "  check         Run all code quality checks (fmt, lint, typecheck)."
	@echo ""
	@echo "Repository Setup:"
	@echo "  repo.init     Set up the Git hooks for this repository (pre-commit, commit-msg)."
	@echo ""
	@echo "Infrastructure & Maintenance:"
	@echo "  infra.deps    (Re)generate requirements.txt and install dependencies into the cache."
	@echo "  infra.coverage Generate HTML coverage report."
	@echo "  infra.clean   Remove all generated files, caches, and stopped containers."
