.PHONY: api web test docker-up
api:
	PYTHONPATH=backend uvicorn app.main:app --reload --port 8000
web:
	cd frontend && npm run dev
test:
	PYTHONPATH=backend pytest -v
docker-up:
	docker compose up --build
