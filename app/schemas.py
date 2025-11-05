from typing import Optional, List
from pydantic import BaseModel, Field


class Lead(BaseModel):
    name: str
    full_address: str
    phone: Optional[str] = None
    website: Optional[str] = None
    rating: Optional[float] = None
    review_count: Optional[int] = None
    business_types: List[str] = Field(default_factory=list)
    maps_url: str
    plus_code: Optional[str] = None


class ErrorInfo(BaseModel):
    message: str
    step: str
    timestamp: float


class ScrapeRequest(BaseModel):
    query: str = Field(..., description="Search query (e.g., 'restaurants')")
    location: str = Field(..., description="Location (e.g., 'New York, NY')")
    max_results: int = Field(default=50, ge=1, le=200, description="Maximum number of results")


class ScrapeResponse(BaseModel):
    leads: List[Lead]
    total: int
    took_ms: int
    errors: List[ErrorInfo] = Field(default_factory=list)