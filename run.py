from dataclasses import dataclass
from typing import Optional
from tenacity import retry, stop_after_attempt, wait_exponential_jitter
from playwright.sync_api import sync_playwright, TimeoutError as PWTimeout
import logging, re

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
)

BASE_URL = "https://books.toscrape.com/"
CATEGORY = "Thriller"

def parse_price(text):
    m = re.search(r"£\s*([0-9]{1,3}(?:,[0-9]{3})*(?:\.[0-9]+)?)", text)
    return float(m.group(1).replace(",", "")) if m else float("inf")

@dataclass
class Result:
    success: bool
    message: str
    cheapest_title: Optional[str] = None
    cheapest_price: Optional[str] = None
    cheapest_url: Optional[str] = None
    expensive_title: Optional[str] = None
    expensive_price: Optional[str] = None
    expensive_url: Optional[str] = None

@retry(stop=stop_after_attempt(3), wait=wait_exponential_jitter(1, 4))
def run_task():
    with sync_playwright() as p:
        browser = p.chromium.launch()
        ctx = browser.new_context()
        page = ctx.new_page()
        
        try:
            logging.info(f"Navigating to {BASE_URL}")
            page.goto(BASE_URL, wait_until="domcontentloaded", timeout=15000)
            
            print(page.title())
            
            logging.info(f"Opening Category: {CATEGORY}")
            page.get_by_role("link", name=CATEGORY, exact=True).click(timeout=15000)
            
            page.get_by_role("heading", name=CATEGORY, exact=True).wait_for(timeout=15000)

            books = page.locator("section ol.row > li")
            books_length = books.count()
            if(books_length == 0):
                raise RuntimeError("No products found in the category grid.")

            books_info = []
            for i in range(books_length):
                book = books.nth(i)
                title = book.get_by_role("heading").inner_text(timeout=5000)
                price = book.locator(".price_color").inner_text(timeout=5000)
                books_info.append((i, title, price))
                
            cheapest = min(books_info, key=lambda x: parse_price(x[2]))
            cheapest_idx, cheapest_title, cheapest_price = cheapest
            logging.info(f"Cheapest in '{CATEGORY}': '{cheapest_title}' at {cheapest_price}")
            
            books.nth(cheapest_idx).get_by_role("link").first.click(timeout=10000)
            page.wait_for_url("**/catalogue/**", timeout=10000)
            page.get_by_role("heading", level=1).wait_for(timeout=10000)
            
            final_cheapest_title = page.get_by_role("heading", level=1).inner_text(timeout=10000)
            final_cheapest_price = page.locator("article.product_page .product_main .price_color").first.inner_text(timeout=10000)
            final_cheapest_url = page.url
   
            page.go_back(wait_until="domcontentloaded", timeout=10000)
            
            expensive = max(books_info, key=lambda x: parse_price(x[2]))
            expensive_idx, expensive_title, expensive_price = expensive
            logging.info(f"Expensive in '{CATEGORY}': '{expensive_title}' at {expensive_price}")
            
            books.nth(expensive_idx).get_by_role("link").first.click(timeout=10000)
            page.wait_for_url("**/catalogue/**", timeout=10000)
            page.get_by_role("heading", level=1).wait_for(timeout=10000)
            
            final_expensive_title = page.get_by_role("heading", level=1).inner_text(timeout=10000)
            final_expensive_price = page.locator("article.product_page .product_main .price_color").first.inner_text(timeout=10000)
            final_expensive_url = page.url
            
            msg = (
                f"Success! Cheapest '{CATEGORY}': '{final_cheapest_title}' at {final_cheapest_price} — {final_cheapest_url} | "
                f"Most expensive '{CATEGORY}': '{final_expensive_title}' at {final_expensive_price} — {final_expensive_url}"
            )
            
            return Result(
                True, msg,
                cheapest_title=final_cheapest_title,
                cheapest_price=final_cheapest_price,
                cheapest_url=final_cheapest_url,
                expensive_title=final_expensive_title,
                expensive_price=final_expensive_price,
                expensive_url=final_expensive_url,
            )
        except PWTimeout as e:
            return Result(False, f"Timeout during automation: {e}")
        except Exception as e:
            return Result(False, f"Unknown Error: {e}")
        finally:
            ctx.close()
            browser.close()

if __name__ == "__main__":
    result = run_task()
    logging.info(result.message)