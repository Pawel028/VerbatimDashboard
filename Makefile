PY ?= python
.PHONY: install demo sample test api dashboard
install:      ; $(PY) -m pip install -e ".[dev,llm]"
demo:         ; voc seed-demo && voc enrich --tenant demo
sample:       ; voc ingest-csv "../comments_*.csv" --tenant sample --name "Instagram sample (real)" && voc enrich --tenant sample
test:         ; $(PY) -m pytest -q
api:          ; voc api
dashboard:    ; voc dashboard
