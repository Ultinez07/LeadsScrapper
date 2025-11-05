import asyncio
import random
import time
import os
import logging
from typing import List, Optional, Tuple, Set
from urllib.parse import quote, urlparse, parse_qs

from playwright.async_api import Page, Browser, async_playwright, Locator
from app.schemas import Lead, ErrorInfo

# Set up logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class GoogleMapsScraper:
    def __init__(self):
        self.timeout = int(os.getenv('REQUEST_TIMEOUT_MS', '45000'))
        self.headless = os.getenv('PLAYWRIGHT_HEADLESS', 'true').lower() == 'true'
        self.proxy = os.getenv('HTTP_PROXY')
        
    async def scrape_leads(self, query: str, location: str, max_results: int) -> Tuple[List[Lead], List[ErrorInfo]]:
        """Main scraping method."""
        leads = []
        errors = []
        seen_cids: Set[str] = set()  # Track seen place IDs for deduplication
        
        async with async_playwright() as p:
            browser_args = {'headless': self.headless}
            if self.proxy:
                browser_args['proxy'] = {'server': self.proxy}
                
            browser = await p.chromium.launch(**browser_args)
            
            try:
                context = await browser.new_context(
                    user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
                    viewport={'width': 1920, 'height': 1080}
                )
                
                # Block unnecessary resources for performance
                await context.route('**/*.{png,jpg,jpeg,gif,svg,webp,css,woff,woff2,ttf,otf}', lambda route: route.abort())
                await context.route('**/analytics/**', lambda route: route.abort())
                await context.route('**/doubleclick/**', lambda route: route.abort())
                
                page = await context.new_page()
                page.set_default_timeout(self.timeout)
                
                # Search and scrape
                search_url = f"https://www.google.com/maps/search/{quote(query)}+{quote(location)}"
                
                try:
                    await page.goto(search_url)
                    await self._wait_for_results(page)
                    
                    # Extract results using improved iteration
                    initial_leads, initial_errors, new_cids = await self._extract_results_improved(page, max_results, seen_cids)
                    leads.extend(initial_leads)
                    errors.extend(initial_errors)
                    seen_cids.update(new_cids)
                    
                    # Scroll to get more results if needed
                    while len(leads) < max_results:
                        scrolled = await self._scroll_for_more_results(page)
                        if not scrolled:
                            break
                            
                        # Add delay between scrolls
                        await asyncio.sleep(random.uniform(0.5, 1.0))
                        
                        # Extract new results
                        new_leads, new_errors, new_cids = await self._extract_results_improved(page, max_results - len(leads), seen_cids)
                        
                        leads.extend(new_leads)
                        errors.extend(new_errors)
                        seen_cids.update(new_cids)
                        
                        if not new_leads:
                            break
                    
                except Exception as e:
                    errors.append(ErrorInfo(
                        message=f"Failed to scrape Google Maps: {str(e)}",
                        step="scraping",
                        timestamp=time.time()
                    ))
                    
            finally:
                await browser.close()
        
        return leads[:max_results], errors
    
    async def _wait_for_results(self, page: Page) -> None:
        """Wait for search results to load."""
        try:
            await page.wait_for_selector('[role="feed"]', timeout=10000)
            await asyncio.sleep(random.uniform(1.0, 2.0))  # Initial wait for content to render
        except Exception:
            # Fallback to any result element
            await page.wait_for_selector('a[href*="maps.google.com"]', timeout=10000)
            await asyncio.sleep(random.uniform(1.0, 2.0))
    
    async def _extract_results_improved(self, page: Page, max_results: int, seen_cids: Set[str]) -> Tuple[List[Lead], List[ErrorInfo], Set[str]]:
        """Extract results using improved iteration with proper per-item handling."""
        leads = []
        errors = []
        new_cids: Set[str] = set()
        
        try:
            # Find the results container
            feed_selector = '[role="feed"]'
            feed = await page.query_selector(feed_selector)
            
            if not feed:
                # Fallback to finding result links directly
                result_links = await page.query_selector_all('a[href*="/place/"]')
            else:
                # Get all result links within the feed
                result_links = await feed.query_selector_all('a[href*="/place/"]')
            
            if not result_links:
                errors.append(ErrorInfo(
                    message="No result links found",
                    step="finding_links",
                    timestamp=time.time()
                ))
                return leads, errors, new_cids
            
            # Iterate through results with proper indexing
            for i in range(min(len(result_links), max_results)):
                try:
                    # Use nth(i) to get the specific item
                    if feed:
                        result_link = await feed.query_selector(f'a[href*="/place/"]:nth-child({i+1})')
                    else:
                        result_link = result_links[i]
                    
                    if not result_link:
                        continue
                    
                    # Extract place ID from URL for deduplication
                    href = await result_link.get_attribute('href')
                    if not href:
                        continue
                    
                    cid = self._extract_cid_from_url(href)
                    if cid and cid in seen_cids:
                        logger.info(f"Skipping duplicate lead with CID: {cid}")
                        continue
                    
                    # Scroll item into view and click
                    await result_link.scroll_into_view_if_needed()
                    await asyncio.sleep(random.uniform(0.2, 0.5))
                    
                    # Get current URL before click to detect navigation
                    url_before_click = page.url
                    
                    # Click the result
                    await result_link.click()
                    
                    # Wait for detail pane to update
                    await self._wait_for_detail_pane_update(page, url_before_click)
                    
                    # Extract lead data from detail pane
                    lead = await self._extract_lead_from_detail_pane(page, href)
                    
                    if lead:
                        leads.append(lead)
                        if cid:
                            new_cids.add(cid)
                        logger.info(f"Extracted lead {i+1}: {lead.name} (CID: {cid})")
                    else:
                        errors.append(ErrorInfo(
                            message=f"Failed to extract lead data for item {i+1}",
                            step="extraction",
                            timestamp=time.time()
                        ))
                    
                    # Go back to results if navigation occurred
                    if page.url != url_before_click:
                        await page.go_back()
                        await asyncio.sleep(random.uniform(0.5, 1.0))
                        
                except Exception as e:
                    errors.append(ErrorInfo(
                        message=f"Failed to process result {i}: {str(e)}",
                        step="processing",
                        timestamp=time.time()
                    ))
                    logger.error(f"Error processing result {i}: {e}")
                    # Try to go back to results
                    try:
                        await page.go_back()
                        await asyncio.sleep(0.5)
                    except:
                        pass
                    continue
                    
        except Exception as e:
            errors.append(ErrorInfo(
                message=f"Failed to extract results: {str(e)}",
                step="extraction",
                timestamp=time.time()
            ))
        
        return leads, errors, new_cids
    
    async def _wait_for_detail_pane_update(self, page: Page, previous_url: str) -> None:
        """Wait for the detail pane to update with new content."""
        try:
            # Wait for URL change or detail pane title to change
            start_time = time.time()
            timeout = 10  # seconds
            
            while time.time() - start_time < timeout:
                current_url = page.url
                
                # Check if URL changed (contains CID)
                if current_url != previous_url and ('cid=' in current_url or '/place/' in current_url):
                    await asyncio.sleep(random.uniform(0.5, 1.0))
                    break
                
                # Check if detail pane title is available
                title_element = await page.query_selector('h1[role="heading"], [aria-level="1"]')
                if title_element:
                    title_text = await title_element.text_content()
                    if title_text and title_text.strip():
                        await asyncio.sleep(random.uniform(0.3, 0.6))
                        break
                
                await asyncio.sleep(0.2)
            
        except Exception as e:
            logger.warning(f"Error waiting for detail pane update: {e}")
            await asyncio.sleep(random.uniform(1.0, 1.5))
    
    async def _extract_lead_from_detail_pane(self, page: Page, maps_url: str) -> Optional[Lead]:
        """Extract lead data from the detail pane (right panel)."""
        try:
            # Extract name from detail pane
            name = await self._extract_name_from_detail_pane(page)
            if not name:
                return None
            
            # Extract other fields from detail pane
            address = await self._extract_address_from_detail_pane(page)
            phone = await self._extract_phone_from_detail_pane(page)
            website = await self._extract_website_from_detail_pane(page)
            rating, review_count = await self._extract_rating_from_detail_pane(page)
            business_types = await self._extract_business_types_from_detail_pane(page)
            plus_code = await self._extract_plus_code_from_detail_pane(page)
            
            # Get the current URL which should contain the place ID
            current_url = page.url
            if current_url != maps_url and ('cid=' in current_url or '/place/' in current_url):
                maps_url = current_url
            
            return Lead(
                name=name,
                full_address=address or "",
                phone=phone,
                website=website,
                rating=rating,
                review_count=review_count,
                business_types=business_types,
                maps_url=maps_url,
                plus_code=plus_code
            )
            
        except Exception as e:
            logger.error(f"Error extracting lead from detail pane: {e}")
            return None
    
    async def _extract_name_from_detail_pane(self, page: Page) -> Optional[str]:
        """Extract business name from detail pane."""
        name_selectors = [
            'h1[role="heading"]',
            '[aria-level="1"]',
            '[data-item-id="title"]',
            'h1.fontHeadlineSmall',
            '.x3AX1-LfntMc-header-title-title'
        ]
        
        for selector in name_selectors:
            try:
                element = await page.query_selector(selector)
                if element:
                    text = await element.text_content()
                    if text and text.strip() and len(text.strip()) > 1:
                        name = text.strip()
                        # Validate it looks like a business name
                        if not any(char in name for char in ['(', ')', '·', '$', '€', '£']) and len(name.split()) <= 6:
                            return name
            except Exception:
                continue
        
        return None
    
    async def _extract_address_from_detail_pane(self, page: Page) -> Optional[str]:
        """Extract address from detail pane."""
        address_selectors = [
            'button[data-item-id="address"]',
            '[data-attrid="kc:/location/location:address"]',
            '.LrzXr',
            '[data-dtype="d3ph"][data-item-id*="address"]',
            'span:has-text("•")'  # Fallback for address with separator
        ]
        
        for selector in address_selectors:
            try:
                elements = await page.query_selector_all(selector)
                for element in elements:
                    text = await element.text_content()
                    if text and text.strip():
                        text = text.strip()
                        # Validate it looks like an address
                        if (len(text) > 10 and 
                            any(char in text for char in ['St', 'Ave', 'Rd', 'Dr', 'Blvd', 'St.', 'Ave.', 'Rd.', 'Dr.']) or
                            any(char.isdigit() for char in text)):
                            return text
            except Exception:
                continue
        
        return None
    
    async def _extract_phone_from_detail_pane(self, page: Page) -> Optional[str]:
        """Extract phone number from detail pane."""
        phone_selectors = [
            'button[data-item-id="phone"]',
            '[data-attrid="kc:/location/location:phone"]',
            'a[href^="tel:"]',
            '[data-dtype="d3ph"][data-item-id*="phone"]',
            'span:has-text("+"):has-text("("):has-text(")")'
        ]
        
        for selector in phone_selectors:
            try:
                element = await page.query_selector(selector)
                if element:
                    text = await element.text_content()
                    if text:
                        text = text.strip()
                        # Validate phone number format
                        if (text.startswith('+') or 
                            text.startswith(('1', '2', '3', '4', '5', '6', '7', '8', '9', '0')) or
                            '(' in text and ')' in text):
                            return text
            except Exception:
                continue
        
        return None
    
    async def _extract_website_from_detail_pane(self, page: Page) -> Optional[str]:
        """Extract website URL from detail pane."""
        website_selectors = [
            'a[data-item-id="authority"]',
            '[data-attrid="kc:/location/location:website"]',
            'a[href^="http"]:not([href*="google"]):not([href*="maps"])',
            'button[data-item-id="website"]',
            '[aria-label*="Website"] a'
        ]
        
        for selector in website_selectors:
            try:
                element = await page.query_selector(selector)
                if element:
                    href = await element.get_attribute('href')
                    if href and href.startswith('http') and 'google.com' not in href:
                        return href
            except Exception:
                continue
        
        return None
    
    async def _extract_rating_from_detail_pane(self, page: Page) -> Tuple[Optional[float], Optional[int]]:
        """Extract rating and review count from detail pane."""
        rating_selectors = [
            '[aria-label*="stars"]',
            'span[role="img"][aria-label*="star"]',
            '.Aq14fc',
            '.MW4etd',
            'div[jsaction*="rating"] span'
        ]
        
        for selector in rating_selectors:
            try:
                element = await page.query_selector(selector)
                if element:
                    # Try aria-label first
                    aria_label = await element.get_attribute('aria-label')
                    if aria_label:
                        rating, review_count = self._parse_rating(aria_label)
                        if rating:
                            return rating, review_count
                    
                    # Fallback to text content
                    text = await element.text_content()
                    if text:
                        rating, review_count = self._parse_rating(text)
                        if rating:
                            return rating, review_count
            except Exception:
                continue
        
        return None, None
    
    async def _extract_business_types_from_detail_pane(self, page: Page) -> List[str]:
        """Extract business types from detail pane."""
        types = []
        
        type_selectors = [
            'button[jsaction*="pane.rating.category"] span',
            '[data-attrid="kc:/location/location:category"] span',
            '.YhemCb',
            'div[role="article"] span[role="text"]',
            'a[href*="/search/"] span'
        ]
        
        for selector in type_selectors:
            try:
                elements = await page.query_selector_all(selector)
                for element in elements:
                    text = await element.text_content()
                    if text and text.strip() and len(text.strip()) > 2:
                        clean_text = text.strip()
                        if clean_text not in types and not clean_text.startswith(('$', '€', '£')):
                            types.append(clean_text)
            except Exception:
                continue
        
        return types
    
    async def _extract_plus_code_from_detail_pane(self, page: Page) -> Optional[str]:
        """Extract plus code from detail pane."""
        plus_code_selectors = [
            '[data-attrid="kc:/location/location:plus_code"]',
            '.Io6YTe',
            'span:has-text("+"):has-text(" ")'
        ]
        
        for selector in plus_code_selectors:
            try:
                element = await page.query_selector(selector)
                if element:
                    text = await element.text_content()
                    if text and '+' in text:
                        return text.strip()
            except Exception:
                continue
        
        return None
    
    def _extract_cid_from_url(self, url: str) -> Optional[str]:
        """Extract CID (place ID) from Google Maps URL."""
        try:
            # First try to extract CID from query parameters
            if 'cid=' in url:
                parsed = urlparse(url)
                query_params = parse_qs(parsed.query)
                cid_list = query_params.get('cid', [])
                if cid_list:
                    return cid_list[0]
            
            # Extract from path after /place/ - look for numeric ID
            if '/place/' in url:
                parts = url.split('/place/')
                if len(parts) > 1:
                    # Look for the last numeric part after /place/
                    for part in parts[1:]:
                        part = part.split('/')[0].split('?')[0]
                        
                        # If it's numeric, return it
                        if part.isdigit():
                            return part
                        
                        # Skip non-numeric place names (like business names)
                        # and continue to next part
        except Exception:
            pass
        
        return None
    
    def _parse_rating(self, rating_text: Optional[str]) -> Tuple[Optional[float], Optional[int]]:
        """Parse rating text to extract rating and review count."""
        if not rating_text:
            return None, None
        
        try:
            # Format is usually "4.5 (150 reviews)" or "4.5 stars"
            rating = None
            review_count = None
            
            # Extract rating (first number)
            import re
            rating_match = re.search(r'(\d+\.?\d*)', rating_text)
            if rating_match:
                try:
                    rating = float(rating_match.group(1))
                except ValueError:
                    pass
            
            # Extract review count from parentheses (handles "150 reviews)" format)
            review_match = re.search(r'\((\d[\d,]*)\s*reviews?\)', rating_text)
            if review_match:
                try:
                    review_count = int(review_match.group(1).replace(',', ''))
                except ValueError:
                    pass
            
            return rating, review_count
            
        except Exception:
            return None, None
    
    async def _scroll_for_more_results(self, page: Page) -> bool:
        """Scroll down to load more results."""
        try:
            # Scroll down in the results feed
            feed = await page.query_selector('[role="feed"]')
            if feed:
                await feed.evaluate('element => element.scrollTo(0, element.scrollHeight)')
                await asyncio.sleep(random.uniform(0.5, 1.0))
                
                # Check if new content loaded
                await asyncio.sleep(random.uniform(1.0, 2.0))
                return True
            
            # Fallback: page down
            await page.keyboard.press('PageDown')
            await asyncio.sleep(random.uniform(0.5, 1.0))
            return True
            
        except Exception:
            return False