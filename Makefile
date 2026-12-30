.PHONY: test demo replay build verify
test:
	PYTHONPATH=apps/api python -m unittest discover -s tests -p 'test_*.py' -v
	npm test
build:
	npm run build
# Sequential: Next type generation and production build share .next.
# No model downloads, external service calls or browser deployment.
verify:
	$(MAKE) test
	npm run typecheck
	npm run lint
	$(MAKE) build
demo: build
	bash scripts/start.sh
replay:
	PYTHONPATH=apps/api python -m failureloop.replay $(BUNDLE)
