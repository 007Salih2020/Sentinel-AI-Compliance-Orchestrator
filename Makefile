.PHONY: setup dev api ui test docker-up docker-down

setup:
	python3 -m venv venv
	. venv/bin/activate && pip install --upgrade pip && pip install -r requirements.txt
	@if [ ! -f .env ]; then cp .env.example .env; fi

dev:
	./start.sh $${PORT:-8501}

api:
	. venv/bin/activate && uvicorn src.main:app --reload --host 0.0.0.0 --port $${API_PORT:-8000}

ui:
	. venv/bin/activate && streamlit run ui.py --server.address 0.0.0.0 --server.port $${UI_PORT:-8501}

test:
	. venv/bin/activate && pytest -v

docker-up:
	docker compose up --build

docker-down:
	docker compose down

