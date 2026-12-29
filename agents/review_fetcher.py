"""
agents/review_fetcher.py — Selenium-based Amazon review scraper.

Uses Chrome headless with multi-tab parallel loading for speed.
Includes graceful browser cleanup on unexpected termination.
"""

import atexit
import re
import signal
import sys
import weakref

from selenium import webdriver
from selenium.common.exceptions import TimeoutException
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC  # noqa: N812 -- Selenium's documented alias
from selenium.webdriver.support.ui import WebDriverWait

from config import MARKETPLACES

# ─────────────────────────────────────────────────────────────────────────────
# Global driver registry for graceful cleanup on unexpected termination
# ─────────────────────────────────────────────────────────────────────────────
_active_drivers = weakref.WeakSet()


def _cleanup_all_drivers():
    """Kill ALL active browser instances. Called on exit/signal."""
    for driver in list(_active_drivers):
        try:
            driver.quit()
            print("[Fetcher] Graceful shutdown: browser closed.")
        except Exception:
            pass


# Register cleanup for normal exit
atexit.register(_cleanup_all_drivers)

# Register cleanup for SIGTERM. Ctrl+C needs nothing: it raises KeyboardInterrupt, then atexit runs.
def _signal_handler(signum, frame):
    _cleanup_all_drivers()
    sys.exit(128 + signum)


try:
    signal.signal(signal.SIGTERM, _signal_handler)
except (OSError, ValueError):
    pass  # Signals can't be set in non-main threads


# ─────────────────────────────────────────────────────────────────────────────
# Browser setup
# ─────────────────────────────────────────────────────────────────────────────

def _create_driver():
    """Create a headless Chrome browser instance optimized for speed."""
    options = Options()
    options.add_argument("--headless=new")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    # Speed: don't wait for every asset — DOM-interactive is enough for
    # our selectors, and images are never needed for text extraction.
    options.page_load_strategy = "eager"
    options.add_argument("--blink-settings=imagesEnabled=false")

    driver = webdriver.Chrome(options=options)
    driver.set_page_load_timeout(25)
    _active_drivers.add(driver)  # Register for graceful cleanup
    return driver


# ─────────────────────────────────────────────────────────────────────────────
# Extraction helpers
# ─────────────────────────────────────────────────────────────────────────────

def _stars(text: str) -> float | None:
    """The rating in "4.5 out of 5 stars", "4,5 von 5 Sternen" or "5つ星のうち4.5"."""
    numbers = [float(n.replace(",", ".")) for n in re.findall(r"\d+(?:[.,]\d+)?", text or "")]
    if text and re.match(r"\s*5つ星", text):
        numbers = numbers[1:]
    return numbers[0] if numbers and 0 < numbers[0] <= 5 else None


def _whole_number(text: str) -> int:
    """The count in "1,234 ratings", "1.234 Bewertungen" or "1 234 évaluations"."""
    match = re.search(r"\d[\d.,\s\u00a0\u202f]*", text or "")
    return int(re.sub(r"\D", "", match.group())) if match else 0


def _product_url(domain: str, asin: str) -> str:
    return f"https://{domain}/dp/{asin}"


def _extract_product_info(driver, asin):
    """Extract product name, rating, and review count from the page."""
    info = {"name": "Unknown Product", "rating": 0.0, "review_count": 0, "category": "Unknown"}

    try:
        title_el = driver.find_element(By.ID, "productTitle")
        info["name"] = title_el.text.strip()
    except Exception:
        pass

    try:
        rating_el = driver.find_element(By.CSS_SELECTOR, "span[data-hook='rating-out-of-text']")
        info["rating"] = _stars(rating_el.text) or 0.0
    except Exception:
        try:
            rating_el = driver.find_element(By.CSS_SELECTOR, "i.a-icon-star span.a-icon-alt")
            info["rating"] = _stars(rating_el.get_attribute("textContent")) or 0.0
        except Exception:
            pass

    try:
        count_el = driver.find_element(By.ID, "acrCustomerReviewCount")
        info["review_count"] = _whole_number(count_el.text)
    except Exception:
        pass

    try:
        breadcrumb = driver.find_element(By.ID, "wayfinding-breadcrumbs_feature_div")
        info["category"] = breadcrumb.text.strip().split("\n")[0]
    except Exception:
        pass

    return info


def _extract_reviews(driver):
    """Extract review divs from the product page (/dp/ or /product-reviews/)."""
    reviews = []
    try:
        review_divs = driver.find_elements(By.CSS_SELECTOR, "[data-hook='review']")
        for div in review_divs[:20]:  # Cap at 20 reviews
            review = {}
            # Title: multiple selector patterns for /dp/ vs /product-reviews/ pages
            try:
                title_els = div.find_elements(
                    By.CSS_SELECTOR,
                    "a[data-hook='review-title'] span:not([class*='a-letter-space']), "
                    "span[data-hook='review-title'] span:not([class*='a-letter-space']), "
                    "[data-hook='review-title']"
                )
                review["title"] = (
                    title_els[-1].get_attribute("textContent").strip() if title_els else ""
                )
            except Exception:
                review["title"] = ""
            # Body: /dp/ uses review-body or reviewRichContentContainer
            try:
                body_els = div.find_elements(
                    By.CSS_SELECTOR,
                    "span[data-hook='review-body'], "
                    "[data-hook='reviewRichContentContainer']"
                )
                if body_els:
                    text = body_els[-1].get_attribute("textContent").strip()
                    # Strip expander UI noise
                    for noise in ("Read moreRead less", "Read more", "Read less"):
                        text = text.replace(noise, "").strip()
                    review["body"] = text
                else:
                    review["body"] = ""
            except Exception:
                review["body"] = ""
            # Rating
            try:
                rating_els = div.find_elements(
                    By.CSS_SELECTOR,
                    "i[data-hook='review-star-rating'] span, "
                    "i[data-hook='cmps-review-star-rating'] span"
                )
                if rating_els:
                    review["rating"] = _stars(rating_els[0].get_attribute("textContent"))
                else:
                    review["rating"] = None
            except Exception:
                review["rating"] = None
            if review.get("title") or review.get("body"):
                reviews.append(review)
    except Exception:
        pass
    return reviews


# ─────────────────────────────────────────────────────────────────────────────
# Reading one product page
# ─────────────────────────────────────────────────────────────────────────────

def _read_page(driver, asin: str, domain: str, marketplace: str) -> dict:
    """Wait for the product page in the current tab, then read the product and its reviews."""
    try:
        WebDriverWait(driver, 10).until(
            EC.presence_of_element_located(
                (By.CSS_SELECTOR, "[data-hook='review'], #productTitle")
            )
        )
    except TimeoutException:
        pass

    product_info = _extract_product_info(driver, asin)
    return {
        "marketplace": domain.removeprefix("www."),
        "marketplace_domain": domain.removeprefix("www."),
        "region": marketplace,
        "asin": asin,
        "product_name": product_info["name"],
        "category": product_info["category"],
        "average_rating": product_info["rating"],
        "total_reviews": product_info["review_count"],
        "reviews": _extract_reviews(driver),
    }


# ─────────────────────────────────────────────────────────────────────────────
# Streaming fetch (generator — opens all tabs, yields results one by one)
# ─────────────────────────────────────────────────────────────────────────────

TABS_AT_ONCE = 10


def _open_tabs(driver, domain: str, asins: list) -> dict:
    """Open one tab per ASIN and return which tab holds which, noted as each one opens."""
    tabs = {}
    for asin in asins:
        driver.switch_to.new_window("tab")
        tabs[asin] = driver.current_window_handle
        driver.execute_script("window.location.href = arguments[0]", _product_url(domain, asin))
    return tabs


def fetch_reviews_streaming(asins: list, marketplace: str = "US"):
    """
    Generator: opens a tab per ASIN, ten at a time, then yields results one by one.
    Used by the SSE streaming endpoint for real-time UI updates. A page that cannot be read
    yields an error for that ASIN and the rest carry on.
    """
    domain = MARKETPLACES[marketplace]
    driver = _create_driver()

    try:
        for start in range(0, len(asins), TABS_AT_ONCE):
            tabs = _open_tabs(driver, domain, asins[start : start + TABS_AT_ONCE])
            for asin, handle in tabs.items():
                try:
                    driver.switch_to.window(handle)
                    yield {
                        "asin": asin,
                        "success": True,
                        "data": _read_page(driver, asin, domain, marketplace),
                    }
                    driver.close()
                except Exception as e:
                    yield {"asin": asin, "success": False, "error": str(e).split("\n")[0]}
            if driver.window_handles:
                driver.switch_to.window(driver.window_handles[0])
    finally:
        driver.quit()
