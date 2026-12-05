.PHONY: all data clean train drift fairness promote kpi test demo tune
all: data clean train drift fairness promote
data:
	python -m data.fetch_data
clean:
	python -m src.clean
train:
	python -m src.train
drift:
	python -m src.monitor data/curated/drift_reference.csv data/curated/drift_comparison.csv
fairness:
	python -m src.fairness
promote:
	python -m src.promote
# Offline LightGBM hyperparameter search (needs `pip install optuna`); writes config/lgbm_params.json.
tune:
	python -m src.tune_lgbm --minutes 15
kpi:
	python -m src.kpi
test:
	python -m pytest -q
# Offline end-to-end demo: tests -> pipeline -> champion selection -> score -> officer review.
demo: test all
	python src/local_demo.py --model $$(python -c "from aws.release import champion; print(champion())") --officer-decision DECLINE --reason "recent late payments"
