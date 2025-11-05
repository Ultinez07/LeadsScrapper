# Google Maps Lead Scraper

A FastAPI-based web scraper for extracting business leads from Google Maps using Playwright.

## Features

- 🚀 FastAPI backend with async scraping
- 🎭 Playwright headless browser automation
- 📊 JSON and CSV export support
- 🚦 Built-in rate limiting
- 🌐 Simple web interface
- ⚡ Optimized performance with resource blocking
- 🔄 Robust error handling and retries

## Quick Start

### Installation

```bash
# Install dependencies
pip install -e .

# Install Playwright browser
playwright install chromium
```

### Running the Application

```bash
# Development mode (auto-reload)
python -m app.main

# Or using the script
dev

# Production mode
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

The application will be available at `http://localhost:8000`

## API Endpoints

### POST /api/scrape-leads
Scrape Google Maps for business leads.

**Request Body:**
```json
{
  "query": "restaurants",
  "location": "New York, NY",
  "max_results": 50
}
```

**Response:**
```json
{
  "leads": [
    {
      "name": "Restaurant Name",
      "full_address": "123 Main St, New York, NY 10001",
      "phone": "+1 555-123-4567",
      "website": "https://example.com",
      "rating": 4.5,
      "review_count": 150,
      "business_types": ["Restaurant", "Italian"],
      "maps_url": "https://maps.google.com/...",
      "plus_code": "X2JQ+2Q New York"
    }
  ],
  "total": 1,
  "took_ms": 2500,
  "errors": []
}
```

### GET /api/scrape-leads.csv
Download results as CSV file.

**Query Parameters:**
- `query`: Search query (required)
- `location`: Location (required) 
- `max_results`: Maximum results (optional, default 50)

### GET /
Web interface for scraping leads.

## Configuration

Environment variables:

- `PLAYWRIGHT_HEADLESS`: Set to `true` for headless mode (default: true)
- `REQUEST_TIMEOUT_MS`: Request timeout in milliseconds (default: 45000)
- `MAX_RESULTS_DEFAULT`: Default max results (default: 50)
- `RATE_LIMIT`: Rate limit in format "X/minute" (default: "5/minute")
- `HTTP_PROXY`: Optional proxy URL

## Docker

```bash
# Build
docker build -t google-maps-scraper .

# Run
docker run -p 8000:8000 google-maps-scraper
```

## Usage Notes

- This scraper uses browser automation to extract data from Google Maps
- Please respect Google's Terms of Service
- Use responsibly and avoid excessive requests
- The scraper includes built-in rate limiting and delays to avoid detection

## License

ISC