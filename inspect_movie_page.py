from playwright.sync_api import sync_playwright

url = "https://starcineplex.com/movies/avengers-doomsday"

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    page = browser.new_page()
    page.goto(url, wait_until="domcontentloaded", timeout=60000)
    page.wait_for_timeout(8000)

    print("\nPAGE TITLE:")
    print(page.title())

    print("\nVISIBLE PAGE TEXT:")
    print(page.locator("body").inner_text()[:12000])

    browser.close()