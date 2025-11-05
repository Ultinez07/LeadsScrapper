.PHONY: dev install format lint clean docker-build docker-run

# Development server
dev:
	python -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

# Install dependencies
install:
	pip install -e .
	playwright install chromium

# Format code
format:
	black app/ static/
	ruff check --fix app/

# Lint code
lint:
	black --check app/ static/
	ruff check app/
	mypy app/

# Clean up
clean:
	find . -type d -name "__pycache__" -delete
	find . -type f -name "*.pyc" -delete
	rm -rf .pytest_cache/ .mypy_cache/

# Docker commands
docker-build:
	docker build -t google-maps-scraper .

docker-run:
	docker run -p 8000:8000 google-maps-scraper

# Test scrape
test-scrape:
	curl -X POST "http://localhost:8000/api/scrape-leads" \
		-H "Content-Type: application/json" \
		-d '{"query": "restaurants", "location": "New York, NY", "max_results": 10}'