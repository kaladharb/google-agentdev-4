.PHONY: install run playground

install:
	uv sync

run:
	uv run uvicorn expense_agent.main:app --host 127.0.0.1 --port 8080

playground:
	uv run adk web expense_agent --host 127.0.0.1 --port 8081 --reload_agents

generate-traces:
	uv run python tests/eval/generate_traces.py

grade:
	uv run python tests/eval/run_grade.py
