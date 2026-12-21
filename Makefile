.PHONY: test demo replay build
test:
	PYTHONPATH=apps/api python -m unittest discover -s tests -p 'test_*.py' -v
	npm test
build:
	npm run build
demo: build
	bash scripts/start.sh
replay:
	PYTHONPATH=apps/api python -m failureloop.replay $(BUNDLE)
