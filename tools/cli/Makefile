.PHONY: check test
check:
	./bloodsport check

test: check
	./bloodsport test
	python3 test_cli.py
	python3 test_api.py
	python3 test_adapter.py
	python3 test_projects.py
	python3 test_sessions.py
	python3 test_parity.py
	python3 test_recorded.py
