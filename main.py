import json
import re
import logging
import sys
from datetime import datetime
from typing import List, Dict, Optional
from seleniumbase import SB

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('freshdi_scraper.log', encoding='utf-8'),
        logging.StreamHandler(sys.stdout)
    ]
)
logger = logging.getLogger(__name__)


def search_freshdi(keyword: str, headless: bool = False) -> Optional[List[Dict]]:
    
    logger.info(f"Starting scrape for keyword: '{keyword}'")
    
    try:
        with SB(uc=True, headless=headless) as sb:
            logger.info("Opening https://freshdi.com/")
            sb.open("https://freshdi.com/")
            sb.sleep(2)
            
            logger.info(f"Entering search keyword: '{keyword}'")
            sb.type('input[placeholder="What are you looking for?"]', keyword)
            sb.sleep(1)
            
            logger.info("Clicking 'Find Suppliers' button")
            sb.click('//button[text()="Find Suppliers"]')
            sb.sleep(3)
            
            current_url = sb.get_current_url()
            logger.info(f"Navigated to: {current_url}")
            
            if "/suppliers" not in current_url:
                logger.error(f"Failed to navigate to suppliers page. Current URL: {current_url}")
                return None
            
            # Ensure at least 30 products are loaded by clicking "View more"
            load_min_products(sb, min_count=30)

            logger.info("Extracting product data from page")
            products = extract_products(sb)
            
            if not products:
                logger.warning("No products extracted from page")
                return None
            
            logger.info(f"Successfully extracted {len(products)} products")
            return products
            
    except Exception as e:
        logger.error(f"Error during scraping: {e}", exc_info=True)
        return None


def load_min_products(sb, min_count: int = 30, max_clicks: int = 20) -> None:
    """Click the 'View more' button until at least min_count products are loaded.

    Args:
        sb: SeleniumBase instance
        min_count: Minimum number of product containers to load
        max_clicks: Safety cap on number of 'View more' clicks
    """
    clicks = 0
    while clicks < max_clicks:
        containers = sb.find_elements("div.MuiGrid-root.MuiGrid-container.css-1vsjo3e")
        if len(containers) >= min_count:
            logger.info(f"Loaded {len(containers)} products (>= {min_count}).")
            break

        # Scroll to bottom to reveal the button
        try:
            sb.scroll_to_bottom()
            sb.sleep(1)
        except Exception:
            pass

        # Try clicking the View more button
        try:
            if sb.is_element_visible("//button[.//p[normalize-space()='View more']]"):
                sb.click("//button[.//p[normalize-space()='View more']]")
                clicks += 1
                logger.info(f"Clicked 'View more' ({clicks}/{max_clicks}).")
                sb.sleep(2)
                continue
        except Exception as e:
            logger.debug(f"View more click attempt failed: {e}")

        # If button not visible, break
        logger.info("No 'View more' button visible. Proceeding with current results.")
        break


def extract_products(sb) -> List[Dict]:
   
    products = []
    
    try:
        product_containers = sb.find_elements("div.MuiGrid-root.MuiGrid-container.css-1vsjo3e")
        logger.info(f"Found {len(product_containers)} product container(s) on the page")
        
        for idx, container in enumerate(product_containers, 1):
            try:
                product_data = extract_product_data(container)
                if product_data:
                    products.append(product_data)
                    logger.debug(f"Extracted product {idx}: {product_data.get('product_name', 'N/A')}")
                
            except Exception as e:
                logger.warning(f"Error extracting product {idx}: {e}")
                continue
        
        return products
        
    except Exception as e:
        logger.error(f"Error finding product containers: {e}")
        return []


def extract_product_data(container) -> Optional[Dict]:
   
    product_data = {}
    
    # Extract Product Name
    try:
        product_name = container.find_element("css selector", "h3.product-name").text.strip()
        product_data['product_name'] = product_name
    except:
        product_data['product_name'] = None
    
    # Extract Price
    try:
        price = container.find_element("css selector", "p.price").text.strip()
        product_data['price'] = price
    except:
        product_data['price'] = None
    
    # Extract MOQ (Minimum Order Quantity)
    try:
        moq_element = container.find_element("xpath", ".//p[contains(@class, 'css-4cjc01')]")
        product_data['moq'] = moq_element.text.strip()
    except:
        product_data['moq'] = None
    
    # Extract Supplier Name and Role
    try:
        supplier_h3 = container.find_element("css selector", "h3.cutoff-text.oneline.css-77ej1k")
        full_text = supplier_h3.text.strip()
        
        match = re.match(r'(.+?)\s*(\(.+\))', full_text)
        if match:
            product_data['supplier_name'] = match.group(1).strip()
            product_data['role'] = match.group(2).strip()
        else:
            product_data['supplier_name'] = full_text
            product_data['role'] = None
    except:
        product_data['supplier_name'] = None
        product_data['role'] = None
    
    # Extract Company Name
    try:
        company_name = container.find_element("css selector", "h3.css-17fguz5").text.strip()
        product_data['company_name'] = company_name
    except:
        product_data['company_name'] = None
    
    # Extract Country
    try:
        country_element = container.find_element("css selector", "p.country_flag span.cutoff-text")
        product_data['country'] = country_element.text.strip()
    except:
        product_data['country'] = None
    
    # Extract Rating from aria-label (e.g., "5 Stars")
    try:
        rating_element = container.find_element("css selector", "span.MuiRating-root[aria-label]")
        aria_label = rating_element.get_attribute("aria-label")
        if aria_label:
            # Extract number from "5 Stars" or "3.5 Stars"
            rating_match = re.search(r'([\d.]+)', aria_label)
            if rating_match:
                product_data['rating'] = rating_match.group(1)
            else:
                product_data['rating'] = aria_label
        else:
            product_data['rating'] = None
    except:
        product_data['rating'] = None
    
    return product_data


def save_to_json(data: List[Dict], keyword: str) -> str:
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"freshdi_{keyword.replace(' ', '_')}_{timestamp}.json"

    output = {
        "metadata": {
            "keyword": keyword,
            "scraped_at": datetime.now().isoformat(),
            "total_products": len(data)
        },
        "products": data
    }

    try:
        with open(filename, 'w', encoding='utf-8') as f:
            json.dump(output, f, indent=2, ensure_ascii=False)
        logger.info(f"Data saved to {filename}")
        return filename
    except Exception as e:
        logger.error(f"Error saving to JSON: {e}")
        raise


def display_summary(products: List[Dict]) -> None:
    print("\n" + "=" * 80)
    print("SCRAPING SUMMARY")
    print("=" * 80)
    print(f"Total Products Extracted: {len(products)}")
    print("=" * 80)
    
    for idx, product in enumerate(products, 1):
        print(f"\nProduct #{idx}:")
        print(f"  Name: {product.get('product_name', 'N/A')}")
        print(f"  Price: {product.get('price', 'N/A')}")
        print(f"  MOQ: {product.get('moq', 'N/A')}")
        print(f"  Supplier: {product.get('supplier_name', 'N/A')}")
        print(f"  Role: {product.get('role', 'N/A')}")
        print(f"  Company: {product.get('company_name', 'N/A')}")
        print(f"  Country: {product.get('country', 'N/A')}")
        print(f"  Rating: {product.get('rating', 'N/A')}")
    
    print("\n" + "=" * 80)


def main():
    """Main execution function."""
    print("=" * 80)
    print("FreshDi B2B Marketplace Scraper")
    print("=" * 80)
    
    keyword = input("\nEnter product/keyword to search: ").strip()
    
    if not keyword:
        logger.error("Keyword cannot be empty")
        sys.exit(1)
    
    headless = input("Run in headless mode? (y/n, default: n): ").strip().lower() == 'y'
    
    products = search_freshdi(keyword, headless=headless)
    
    if not products:
        logger.error("Scraping failed or no products found")
        sys.exit(1)
    
    display_summary(products)
    
    try:
        filename = save_to_json(products, keyword)
        print(f"\nResults saved to: {filename}")
        logger.info("Scraping completed successfully")
        
    except Exception as e:
        logger.error(f"Failed to save results: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
