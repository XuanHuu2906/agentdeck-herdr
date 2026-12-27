.PHONY: check test install uninstall doctor build-release clean

check:
	bash -n install.sh uninstall.sh update.sh doctor.sh scripts/build-release.sh
	python3 -m py_compile orchestrator/orch_lib/*.py orchestrator/launchers/agentdeck-orch mcp/herdr_parent_report_mcp/*.py
	python3 -c 'import json, glob; [json.load(open(f)) for f in glob.glob("orchestrator/*/*.json") + glob.glob("desktop/*/*.json") + glob.glob("desktop/*/*/*.json")]'

test:
	PYTHONPATH=mcp python3 -m unittest discover -s mcp/tests -v
	PYTHONPATH=orchestrator python3 -m unittest discover -s tests/unit -v
	PYTHONPATH=orchestrator python3 -m unittest discover -s tests/integration -v
	PYTHONPATH=orchestrator python3 -m unittest discover -s tests/installer -v
	PYTHONPATH=orchestrator python3 -m unittest discover -s tests/security -v

install:
	./install.sh

uninstall:
	./uninstall.sh

doctor:
	./doctor.sh

build-release:
	./scripts/build-release.sh

clean:
	rm -rf dist
	find . -name "__pycache__" -type d -exec rm -rf {} + 2>/dev/null || true
