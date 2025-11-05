import csv
import io
import json
from typing import List

from app.schemas import Lead


def generate_csv(leads: List[Lead]) -> bytes:
    """Generate CSV bytes from leads list."""
    output = io.StringIO()
    
    if not leads:
        return output.getvalue().encode('utf-8')
    
    fieldnames = [
        'name', 'full_address', 'phone', 'website', 'rating', 
        'review_count', 'business_types', 'maps_url', 'plus_code'
    ]
    
    writer = csv.DictWriter(output, fieldnames=fieldnames)
    writer.writeheader()
    
    for lead in leads:
        writer.writerow({
            'name': lead.name,
            'full_address': lead.full_address,
            'phone': lead.phone or '',
            'website': lead.website or '',
            'rating': lead.rating or '',
            'review_count': lead.review_count or '',
            'business_types': '; '.join(lead.business_types),
            'maps_url': lead.maps_url,
            'plus_code': lead.plus_code or '',
        })
    
    return output.getvalue().encode('utf-8')


def generate_json(leads: List[Lead]) -> bytes:
    """Generate JSON bytes from leads list."""
    data = [lead.model_dump() for lead in leads]
    return json.dumps(data, indent=2, ensure_ascii=False).encode('utf-8')