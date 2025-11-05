#!/usr/bin/env python3
"""
Integration test for Google Maps scraper deduplication fix.
Tests that the scraper returns unique business names for different listings.
"""

import asyncio
import sys
import os
from typing import Set

# Add the app directory to the path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'app'))

from app.scraper.google_maps import GoogleMapsScraper
from app.schemas import Lead


async def test_unique_business_names():
    """Test that the scraper returns unique business names."""
    print("🧪 Testing Google Maps scraper deduplication...")
    
    scraper = GoogleMapsScraper()
    
    # Test with a query that should return multiple results
    query = "coffee shops"
    location = "Seattle, WA"
    max_results = 20
    
    print(f"📍 Searching for: {query} in {location}")
    print(f"🎯 Max results: {max_results}")
    
    try:
        leads, errors = await scraper.scrape_leads(query, location, max_results)
        
        print(f"\n📊 Results:")
        print(f"   Leads found: {len(leads)}")
        print(f"   Errors: {len(errors)}")
        
        if errors:
            print("\n⚠️  Errors encountered:")
            for error in errors:
                print(f"   - {error.message}")
        
        if not leads:
            print("❌ No leads found. Test failed.")
            return False
        
        # Check for unique names
        names: Set[str] = set()
        duplicate_names: Set[str] = set()
        
        print(f"\n🏢 Business names found:")
        for i, lead in enumerate(leads, 1):
            name = lead.name.strip()
            print(f"   {i:2d}. {name}")
            
            if name in names:
                duplicate_names.add(name)
            names.add(name)
        
        # Test results
        unique_count = len(names)
        total_count = len(leads)
        
        print(f"\n🔍 Deduplication analysis:")
        print(f"   Total leads: {total_count}")
        print(f"   Unique names: {unique_count}")
        print(f"   Duplicate names: {len(duplicate_names)}")
        
        if duplicate_names:
            print(f"   Duplicates: {', '.join(duplicate_names)}")
        
        # Evaluate test results
        success = True
        
        # Check if we have enough results
        if total_count < 5:
            print(f"⚠️  Warning: Only {total_count} leads found, expected at least 5")
        
        # Check for duplicates
        if len(duplicate_names) > 0:
            print(f"❌ FAILED: Found {len(duplicate_names)} duplicate business names")
            success = False
        else:
            print("✅ PASSED: All business names are unique")
        
        # Check if we have a reasonable number of results
        if total_count >= 10:
            print("✅ PASSED: Found 10+ unique leads")
        elif total_count >= 5:
            print("✅ PASSED: Found 5+ unique leads")
        else:
            print("⚠️  Warning: Found fewer than 5 leads")
        
        # Test individual lead data quality
        print(f"\n📋 Lead data quality:")
        leads_with_address = sum(1 for lead in leads if lead.full_address)
        leads_with_phone = sum(1 for lead in leads if lead.phone)
        leads_with_website = sum(1 for lead in leads if lead.website)
        leads_with_rating = sum(1 for lead in leads if lead.rating is not None)
        
        print(f"   With address: {leads_with_address}/{total_count} ({leads_with_address/total_count*100:.1f}%)")
        print(f"   With phone: {leads_with_phone}/{total_count} ({leads_with_phone/total_count*100:.1f}%)")
        print(f"   With website: {leads_with_website}/{total_count} ({leads_with_website/total_count*100:.1f}%)")
        print(f"   With rating: {leads_with_rating}/{total_count} ({leads_with_rating/total_count*100:.1f}%)")
        
        # Show sample lead details
        if leads:
            print(f"\n📄 Sample lead details:")
            sample = leads[0]
            print(f"   Name: {sample.name}")
            print(f"   Address: {sample.full_address}")
            print(f"   Phone: {sample.phone}")
            print(f"   Website: {sample.website}")
            print(f"   Rating: {sample.rating} ({sample.review_count} reviews)")
            print(f"   Business types: {', '.join(sample.business_types)}")
            print(f"   Maps URL: {sample.maps_url}")
        
        return success
        
    except Exception as e:
        print(f"❌ Test failed with exception: {e}")
        import traceback
        traceback.print_exc()
        return False


async def test_cid_deduplication():
    """Test that CID-based deduplication works."""
    print("\n🧪 Testing CID-based deduplication...")
    
    # This test would require a more complex setup with mocked HTML
    # For now, we'll just verify the CID extraction works
    scraper = GoogleMapsScraper()
    
    test_urls = [
        "https://www.google.com/maps/place/Starbucks/place/12345",
        "https://www.google.com/maps/place/Coffee+Shop/data=!4m2!3m1!1s0x123:0x456?cid=123456789",
        "https://www.google.com/maps/place/Test+Cafe/place/98765",
        "https://www.google.com/maps/place/Another+Shop/data=!4m2!3m1!1s0x789:0xabc?cid=987654321"
    ]
    
    extracted_cids = []
    for url in test_urls:
        cid = scraper._extract_cid_from_url(url)
        extracted_cids.append(cid)
        print(f"   URL: {url[:50]}... -> CID: {cid}")
    
    # Check if we got different CIDs
    unique_cids = set(filter(None, extracted_cids))
    print(f"   Unique CIDs extracted: {len(unique_cids)}")
    
    if len(unique_cids) >= 2:
        print("✅ PASSED: CID extraction works for different URLs")
        return True
    else:
        print("❌ FAILED: CID extraction not working properly")
        return False


async def main():
    """Run all tests."""
    print("🗺️  Google Maps Scraper Integration Tests")
    print("=" * 50)
    
    # Run tests
    test1_result = await test_unique_business_names()
    test2_result = await test_cid_deduplication()
    
    # Summary
    print("\n" + "=" * 50)
    print("📊 Test Summary:")
    print(f"   Unique names test: {'✅ PASSED' if test1_result else '❌ FAILED'}")
    print(f"   CID deduplication test: {'✅ PASSED' if test2_result else '❌ FAILED'}")
    
    overall_success = test1_result and test2_result
    print(f"   Overall result: {'✅ ALL TESTS PASSED' if overall_success else '❌ SOME TESTS FAILED'}")
    
    return overall_success


if __name__ == "__main__":
    # Set environment for testing
    os.environ['PLAYWRIGHT_HEADLESS'] = 'true'
    
    # Run tests
    success = asyncio.run(main())
    
    # Exit with appropriate code
    sys.exit(0 if success else 1)