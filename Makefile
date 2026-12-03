# LAB 19 · Agent 2 pipeline
# Teammate with Ollama: `make check && make pilot && make full && make filter`

PYTHON ?= python
N ?= 60
K ?= 4
SEED_START ?= 0
MODEL ?=
TEMPERATURE ?= 0.7

.PHONY: check pilot full filter dry-run all clean-data docker-up docker-down docker-pipeline

check:
	$(PYTHON) -m src.ollama_client

pilot:
	$(PYTHON) -m src.generate --pilot $(if $(MODEL),--model $(MODEL),) --temperature $(TEMPERATURE)

full:
	$(PYTHON) -m src.generate --n $(N) --k $(K) --seed-start $(SEED_START) $(if $(MODEL),--model $(MODEL),) --temperature $(TEMPERATURE)

filter:
	$(PYTHON) -m src.filter

dry-run:
	$(PYTHON) -m src.generate --pilot --dry-run
	$(PYTHON) -m src.filter

all: check pilot filter

docker-up:
	bash scripts/docker_up.sh

docker-down:
	docker compose down

docker-pipeline:
	docker compose --profile pipeline run --rm pipeline

clean-data:
	$(PYTHON) -c "from pathlib import Path; p=Path('data'); \
[f.unlink() for f in p.glob('*.jsonl')]; \
(p/'stats.json').unlink(missing_ok=True); print('cleaned data/')"
