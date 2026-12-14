# Atalhos. Sem make, use os comandos Python do README.
PYTHON ?= python

up:
	docker compose up -d --build --wait

clean-up:
	docker compose down -v
	docker compose up -d --build --wait

test:
	$(PYTHON) -m pytest tests -q

eval:
	$(PYTHON) -m evals.runner

gate:
	$(PYTHON) -m evals.gate
