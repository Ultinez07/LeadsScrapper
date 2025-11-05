import asyncio
import os
import time
from typing import List

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import HTMLResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware

from app.schemas import ScrapeRequest, ScrapeResponse, Lead, ErrorInfo
from app.scraper.google_maps import GoogleMapsScraper
from app.utils.export import generate_csv, generate_json

# Rate limiting setup
rate_limit = os.getenv('RATE_LIMIT', '5/minute')
limit_calls, limit_period = rate_limit.split('/')
limiter = Limiter(key_func=get_remote_address)

# FastAPI app
app = FastAPI(
    title="Google Maps Lead Scraper",
    description="API for scraping business leads from Google Maps",
    version="1.0.0"
)

# Add rate limiting middleware
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
app.add_middleware(SlowAPIMiddleware)

# Mount static files
app.mount("/static", StaticFiles(directory="static"), name="static")

# Global scraper instance
scraper = GoogleMapsScraper()


@app.get("/", response_class=HTMLResponse)
async def root():
    """Serve the main web interface."""
    try:
        with open("static/index.html", "r", encoding="utf-8") as f:
            return HTMLResponse(content=f.read())
    except FileNotFoundError:
        return HTMLResponse(content="""
        <html>
            <head><title>Google Maps Lead Scraper</title></head>
            <body>
                <h1>Google Maps Lead Scraper</h1>
                <p>Static files not found. Please check the installation.</p>
            </body>
        </html>
        """)


@app.post("/api/scrape-leads", response_model=ScrapeResponse)
@limiter.limit(f"{limit_calls}/{limit_period}")
async def scrape_leads(request: Request, scrape_request: ScrapeRequest):
    """Scrape Google Maps for business leads."""
    start_time = time.time()
    
    try:
        # Validate inputs
        if not scrape_request.query.strip():
            raise HTTPException(status_code=400, detail="Query cannot be empty")
        
        if not scrape_request.location.strip():
            raise HTTPException(status_code=400, detail="Location cannot be empty")
        
        # Scrape leads
        leads, errors = await scraper.scrape_leads(
            query=scrape_request.query,
            location=scrape_request.location,
            max_results=scrape_request.max_results
        )
        
        # Calculate execution time
        took_ms = int((time.time() - start_time) * 1000)
        
        return ScrapeResponse(
            leads=leads,
            total=len(leads),
            took_ms=took_ms,
            errors=errors
        )
        
    except Exception as e:
        # Return error response
        took_ms = int((time.time() - start_time) * 1000)
        error = ErrorInfo(
            message=str(e),
            step="api_request",
            timestamp=time.time()
        )
        
        return ScrapeResponse(
            leads=[],
            total=0,
            took_ms=took_ms,
            errors=[error]
        )


@app.get("/api/scrape-leads.csv")
@limiter.limit(f"{limit_calls}/{limit_period}")
async def scrape_leads_csv(
    request: Request,
    query: str,
    location: str,
    max_results: int = 50
):
    """Scrape leads and return as CSV file."""
    try:
        # Validate inputs
        if not query.strip():
            raise HTTPException(status_code=400, detail="Query parameter cannot be empty")
        
        if not location.strip():
            raise HTTPException(status_code=400, detail="Location parameter cannot be empty")
        
        # Scrape leads
        leads, errors = await scraper.scrape_leads(
            query=query,
            location=location,
            max_results=max_results
        )
        
        # Generate CSV
        csv_data = generate_csv(leads)
        
        # Return CSV file
        return Response(
            content=csv_data,
            media_type="text/csv",
            headers={
                "Content-Disposition": f"attachment; filename=leads_{query}_{location}.csv"
            }
        )
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/health")
async def health_check():
    """Health check endpoint."""
    return {"status": "healthy", "timestamp": time.time()}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)