.PHONY: all data clean train drift test
all: data clean train drift
data:
	python -m data.fetch_data
clean:
	python -m src.clean
train:
	python -m src.train
drift:
	python -m src.monitor data/curated/drift_reference.csv data/curated/drift_comparison.csv
test:
	python -m pytest -q
