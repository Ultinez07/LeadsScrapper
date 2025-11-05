import asyncio
import random
import time
import os
from typing import List, Optional, Tuple
from urllib.parse import quote

from playwright.async_api import Page, Browser, async_playwright
from app.schemas import Lead, ErrorInfo


class GoogleMapsScraper:
    def __init__(self):
        self.timeout = int(os.getenv('REQUEST_TIMEOUT_MS', '45000'))
        self.headless = os.getenv('PLAYWRIGHT_HEADLESS', 'true').lower() == 'true'
        self.proxy = os.getenv('HTTP_PROXY')
        
    async def scrape_leads(self, query: str, location: str, max_results: int) -> Tuple[List[Lead], List[ErrorInfo]]:
        """Main scraping method."""
        leads = []
        errors = []
        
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
                    
                    # Extract results from the sidebar
                    initial_leads, initial_errors = await self._extract_results_from_sidebar(page, max_results)
                    leads.extend(initial_leads)
                    errors.extend(initial_errors)
                    
                    # Scroll to get more results if needed
                    while len(leads) < max_results:
                        scrolled = await self._scroll_for_more_results(page)
                        if not scrolled:
                            break
                            
                        # Add delay between scrolls
                        await asyncio.sleep(random.uniform(0.5, 1.0))
                        
                        # Extract new results
                        new_leads, new_errors = await self._extract_results_from_sidebar(page, max_results - len(leads))
                        
                        # Only add leads we haven't seen before
                        existing_urls = {lead.maps_url for lead in leads}
                        for lead in new_leads:
                            if lead.maps_url not in existing_urls:
                                leads.append(lead)
                                existing_urls.add(lead.maps_url)
                        
                        errors.extend(new_errors)
                        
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
    
    async def _extract_results_from_sidebar(self, page: Page, max_results: int) -> Tuple[List[Lead], List[ErrorInfo]]:
        """Extract results from the sidebar list."""
        leads = []
        errors = []
        
        try:
            # Look for result items in the sidebar
            result_selectors = [
                'a[href*="maps.google.com/place"]',
                '[role="feed"] a[href*="/place/"]',
                'div[role="article"] a[href*="/place/"]',
                '.Nv2PK a[href*="/place/"]'
            ]
            
            result_elements = []
            for selector in result_selectors:
                elements = await page.query_selector_all(selector)
                if elements:
                    result_elements = elements
                    break
            
            if not result_elements:
                # Try to find any links that look like place links
                all_links = await page.query_selector_all('a[href*="/place/"]')
                result_elements = all_links
            
            for i, element in enumerate(result_elements[:max_results]):
                try:
                    lead = await self._extract_lead_from_link(page, element)
                    if lead:
                        leads.append(lead)
                except Exception as e:
                    errors.append(ErrorInfo(
                        message=f"Failed to extract lead {i}: {str(e)}",
                        step="extraction",
                        timestamp=time.time()
                    ))
                    continue
                    
        except Exception as e:
            errors.append(ErrorInfo(
                message=f"Failed to find result elements: {str(e)}",
                step="finding_elements",
                timestamp=time.time()
            ))
        
        return leads, errors
    
    async def _extract_lead_from_link(self, page: Page, link_element) -> Optional[Lead]:
        """Extract lead data from a link element and its parent container."""
        try:
            # Get the href for maps URL
            href = await link_element.get_attribute('href')
            if not href:
                return None
                
            maps_url = href if href.startswith('http') else f"https://www.google.com{href}"
            
            # Find the parent container that contains all the info
            container = link_element
            for _ in range(5):  # Go up at most 5 levels to find container
                parent = await container.query_selector('xpath=./..')
                if parent:
                    container = parent
                else:
                    break
            
            # Extract name - look for the main business name
            name = await self._extract_name(container)
            if not name:
                return None
            
            # Extract other basic info
            address = await self._extract_address(container)
            rating, review_count = await self._extract_rating(container)
            
            # Try to get more details by clicking the link
            phone, website, business_types, plus_code = await self._get_detailed_info(page, link_element)
            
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
            print(f"Error extracting lead from link: {e}")
            return None
    
    async def _extract_name(self, container) -> Optional[str]:
        """Extract business name from container."""
        name_selectors = [
            'div.fontHeadlineSmall',
            '.qBF1Pd',
            'a[href*="/place/"] div.fontHeadlineSmall',
            'div[role="article"] .fontHeadlineSmall'
        ]
        
        for selector in name_selectors:
            name_element = await container.query_selector(selector)
            if name_element:
                name = await name_element.text_content()
                if name and name.strip() and len(name.strip()) > 1:
                    name = name.strip()
                    # Check if it looks like a business name
                    if not any(char in name for char in ['(', ')', '·', '$', '€', '£']) and len(name.split()) <= 5:
                        return name
        return None
    
    async def _extract_address(self, container) -> Optional[str]:
        """Extract address from container."""
        address_elements = await container.query_selector_all('div.fontBodySmall, .W4Efsd, .dqLxJf')
        for element in address_elements:
            text = await element.text_content()
            if text and text.strip():
                text = text.strip()
                # Skip if it looks like rating or price
                if not any(char in text for char in ['★', '€', '$', '£', '(']) and len(text) > 10:
                    return text
        return None
    
    async def _extract_rating(self, container) -> Tuple[Optional[float], Optional[int]]:
        """Extract rating and review count from container."""
        rating_selectors = [
            'span[role="img"][aria-label*="star"]',
            '.MW4etd',
            'span[aria-label*="stars"]',
            '.UY7F9'
        ]
        
        for selector in rating_selectors:
            rating_element = await container.query_selector(selector)
            if rating_element:
                # Try to get aria-label first
                aria_label = await rating_element.get_attribute('aria-label')
                if aria_label:
                    rating, review_count = self._parse_rating(aria_label)
                    if rating:
                        return rating, review_count
                
                # Fallback to text content
                text = await rating_element.text_content()
                if text:
                    rating, review_count = self._parse_rating(text)
                    if rating:
                        return rating, review_count
        
        return None, None
    
    async def _get_detailed_info(self, page: Page, link_element) -> Tuple[Optional[str], Optional[str], List[str], Optional[str]]:
        """Get detailed info by clicking on a result."""
        phone = None
        website = None
        business_types = []
        plus_code = None
        
        try:
            # Store current URL
            original_url = page.url
            
            # Click the link to open details
            await link_element.click()
            await asyncio.sleep(random.uniform(1.0, 2.0))
            
            # Wait for details to load
            await page.wait_for_timeout(2000)
            
            # Extract detailed information
            phone = await self._safe_get_phone(page)
            website = await self._safe_get_website(page)
            business_types = await self._extract_business_types(page)
            plus_code = await self._safe_get_text(page, '[data-attrid="code"], .Io6YTe')
            
            # Go back to results
            if page.url != original_url:
                await page.go_back()
                await page.wait_for_timeout(1000)
                
        except Exception as e:
            print(f"Error getting detailed info: {e}")
            # Try to go back to original page
            try:
                await page.go_back()
            except:
                pass
        
        return phone, website, business_types, plus_code
    
    async def _safe_get_text(self, page: Page, selector: str) -> Optional[str]:
        """Safely get text content from an element."""
        try:
            element = await page.query_selector(selector)
            if element:
                text = await element.text_content()
                return text.strip() if text else None
        except Exception:
            pass
        return None
    
    async def _safe_get_phone(self, page: Page) -> Optional[str]:
        """Extract phone number with multiple selectors."""
        selectors = [
            '[data-dtype="d3ph"][data-item-id*="phone"]',
            '[data-attrid="phone"]',
            'span[data-dtype="d3ph"]:has-text("+")',
            'a[href^="tel:"]',
            'button[data-item-id*="phone"]',
            '.LrzXr',
            'span:has-text("("):has-text(")")'
        ]
        
        for selector in selectors:
            try:
                element = await page.query_selector(selector)
                if element:
                    text = await element.text_content()
                    if text and ('+' in text or text.startswith(('1', '2', '3', '4', '5', '6', '7', '8', '9', '0'))):
                        return text.strip()
            except Exception:
                continue
        
        return None
    
    async def _safe_get_website(self, page: Page) -> Optional[str]:
        """Extract website URL."""
        selectors = [
            'a[data-attrid="website"]',
            'a[data-item-id*="authority"]',
            'a[href*="http"]:not([href*="google"]):not([href*="maps"])',
            'button[data-item-id*="website"]'
        ]
        
        for selector in selectors:
            try:
                website_element = await page.query_selector(selector)
                if website_element:
                    href = await website_element.get_attribute('href')
                    if href and href.startswith('http') and 'google.com' not in href:
                        return href
            except Exception:
                continue
        
        return None
    
    async def _extract_business_types(self, page: Page) -> List[str]:
        """Extract business types/categories."""
        types = []
        
        selectors = [
            '[data-attrid="category"] span',
            'button[jsaction*="category"] span',
            '.YhemCb',
            'div[role="article"] span[role="text"]',
            'a[href*="/search/"] span'
        ]
        
        for selector in selectors:
            try:
                category_elements = await page.query_selector_all(selector)
                for element in category_elements:
                    text = await element.text_content()
                    if text and text.strip() and len(text.strip()) > 2:
                        clean_text = text.strip()
                        if clean_text not in types and not clean_text.startswith(('$', '€', '£')):
                            types.append(clean_text)
            except Exception:
                continue
        
        return types
    
    def _parse_rating(self, rating_text: Optional[str]) -> Tuple[Optional[float], Optional[int]]:
        """Parse rating text to extract rating and review count."""
        if not rating_text:
            return None, None
        
        try:
            # Format is usually "4.5 (150 reviews)" or "4.5 stars"
            parts = rating_text.split()
            
            rating = None
            review_count = None
            
            if parts:
                # First part is usually the rating
                try:
                    rating = float(parts[0])
                except ValueError:
                    pass
            
            # Look for review count in parentheses
            for part in parts:
                if '(' in part and ')' in part:
                    num_str = part.replace('(', '').replace(')', '').replace(',', '')
                    try:
                        review_count = int(num_str)
                        break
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