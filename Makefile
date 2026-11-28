# Mercury Analytics development commands. Run from the project root.
# `make` (or `make all`) runs the pipeline end to end and then the data-quality tests.

PYTHON ?= python3
VENV ?= .venv
PY := $(if $(wildcard $(VENV)/bin/python),$(VENV)/bin/python,$(PYTHON))

.PHONY: all setup generate-data build pipeline incremental test report dashboard clean help

all: pipeline test

help:
	@echo "make setup          create .venv and install pinned dependencies"
	@echo "make generate-data  write synthetic source CSVs to data/raw"
	@echo "make build          rebuild data/processed/mercury.duckdb from existing CSVs"
	@echo "make pipeline       generate-data + build (full refresh of the 2025 extract)"
	@echo "make incremental    write the January 2026 batch and load it into the existing database"
	@echo "make test           run the pytest data-quality suite (builds its own temp copy)"
	@echo "make report         print the analytics views"
	@echo "make dashboard      generate the static dashboard in site/ from the database"
	@echo "make all            pipeline + test (default)"
	@echo "make clean          remove generated CSVs and the DuckDB file"

setup:
	$(PYTHON) -m venv $(VENV)
	$(VENV)/bin/pip install -r requirements.txt

generate-data:
	$(PY) -m data_generator --out data/raw

build:
	$(PY) -m etl.run_pipeline --skip-generate

pipeline:
	$(PY) -m etl.run_pipeline

incremental:
	$(PY) -m etl.run_pipeline --mode incremental

test:
	$(PY) -m pytest --junitxml=reports/pytest-junit.xml

report:
	$(PY) -m etl.report

dashboard:
	$(PY) -m etl.dashboard

clean:
	rm -rf data/raw/*.csv data/raw/batches data/processed/*.duckdb data/processed/*.duckdb.wal site reports
