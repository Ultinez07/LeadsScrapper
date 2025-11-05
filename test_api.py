#!/usr/bin/env python3
"""
Test script for Google Maps Lead Scraper API
"""

import requests
import json
import time


def test_api():
    """Test the scraper API with sample queries."""
    base_url = "http://localhost:8000"
    
    print("🗺️  Testing Google Maps Lead Scraper API")
    print("=" * 50)
    
    # Test health endpoint
    print("\n1. Testing health endpoint...")
    try:
        response = requests.get(f"{base_url}/api/health")
        if response.status_code == 200:
            print("✅ Health check passed")
            print(f"   Response: {response.json()}")
        else:
            print(f"❌ Health check failed: {response.status_code}")
    except Exception as e:
        print(f"❌ Health check error: {e}")
        return
    
    # Test scraping endpoint
    print("\n2. Testing scraping endpoint...")
    test_data = {
        "query": "coffee shops",
        "location": "San Francisco, CA", 
        "max_results": 3
    }
    
    try:
        start_time = time.time()
        response = requests.post(
            f"{base_url}/api/scrape-leads",
            json=test_data,
            timeout=60
        )
        end_time = time.time()
        
        if response.status_code == 200:
            data = response.json()
            print("✅ Scrape request successful")
            print(f"   Time taken: {end_time - start_time:.2f}s")
            print(f"   Leads found: {data['total']}")
            print(f"   API time: {data['took_ms']}ms")
            
            if data['leads']:
                print("\n   Sample leads:")
                for i, lead in enumerate(data['leads'][:2], 1):
                    print(f"   {i}. {lead['name']}")
                    print(f"      Address: {lead['full_address'][:50]}...")
                    print(f"      Rating: {lead['rating']}")
                    print(f"      Website: {lead['website']}")
                    print()
            
            if data['errors']:
                print(f"⚠️  Errors encountered: {len(data['errors'])}")
                for error in data['errors']:
                    print(f"   - {error['message']}")
        else:
            print(f"❌ Scrape request failed: {response.status_code}")
            print(f"   Response: {response.text}")
            
    except Exception as e:
        print(f"❌ Scrape request error: {e}")
    
    # Test CSV endpoint
    print("\n3. Testing CSV export endpoint...")
    try:
        params = {
            "query": "restaurants",
            "location": "Seattle, WA",
            "max_results": 2
        }
        
        response = requests.get(
            f"{base_url}/api/scrape-leads.csv",
            params=params,
            timeout=60
        )
        
        if response.status_code == 200:
            print("✅ CSV export successful")
            print(f"   Content type: {response.headers.get('content-type')}")
            print(f"   Content length: {len(response.content)} bytes")
            print(f"   Filename: {response.headers.get('content-disposition')}")
            
            # Show first few lines of CSV
            lines = response.text.split('\n')[:5]
            print("   CSV preview:")
            for line in lines:
                print(f"   {line}")
        else:
            print(f"❌ CSV export failed: {response.status_code}")
            
    except Exception as e:
        print(f"❌ CSV export error: {e}")
    
    print("\n" + "=" * 50)
    print("🎉 API testing complete!")
    print(f"📊 Web interface: {base_url}")
    print(f"📚 API docs: {base_url}/docs")


if __name__ == "__main__":
    test_api()