"""Browser smoke test against real compiled frontend and backend (local mode).
Optional dev dependency: pip install playwright; playwright install chromium.
"""
from pathlib import Path
import os, re, shutil
from playwright.sync_api import sync_playwright, expect
from server import live_server

ROOT=Path(__file__).resolve().parents[1]
def run(url):
    with sync_playwright() as p:
        chrome=os.getenv("CHROME_PATH") or (None if Path(p.chromium.executable_path).is_file() else shutil.which("chromium") or shutil.which("google-chrome"))
        browser=p.chromium.launch(headless=True, executable_path=chrome)
        page=browser.new_page(viewport={"width":1280,"height":820})
        errors=[]
        page.on("pageerror",lambda error:errors.append(str(error)))
        page.goto(url, wait_until="domcontentloaded")
        page.get_by_role("link",name="Sign up").click()
        page.get_by_label("Name",exact=True).fill("Demo Tester")
        page.get_by_label("Email",exact=True).fill("demo@example.test")
        page.get_by_label("Password",exact=True).fill("TestPassword123")
        page.get_by_role("button",name="Sign up").click()
        expect(page.get_by_role("heading",name="Your profile")).to_be_visible()
        page.get_by_label("Delivery address").fill("Test delivery address")
        page.get_by_label("City",exact=True).select_option("Bengaluru")
        page.get_by_label("peanut",exact=True).check()
        page.get_by_role("button",name="Save profile").click()
        expect(page.get_by_text("Profile saved",exact=True)).to_be_visible()
        page.get_by_role("link",name="Order food").click()
        idea=page.get_by_role("button",name="Veg dinner for two under ₹400",exact=True)
        expect(idea).to_be_visible()
        def send(message):
            page.get_by_label("Message Genie").fill(message)
            page.get_by_role("button",name="Send",exact=True).click()
        send("order something spicy vegetarian under ₹300 that arrives in 30 minutes, no peanuts")
        expect(page.get_by_role("heading",name="Check your order")).to_be_visible(timeout=25000)
        confirm=page.get_by_role("button",name=re.compile(r"Confirm order,"))
        expect(confirm).to_be_enabled(timeout=25000)
        expect(idea).not_to_be_visible()
        token=page.evaluate("sessionStorage.getItem('tg_token')")
        headers={"Authorization":"Bearer "+token}
        cart=page.request.get(url+"/api/cart",headers=headers).json()
        assert cart["items"] and 0 < cart["total"] <= 300 and cart["eta_minutes"]<=30
        assert all("peanut" not in i["allergens"] and i["veg_type"]=="veg" for i in cart["items"])
        assert page.request.get(url+"/api/orders",headers=headers).json()["orders"]==[]
        if os.getenv("UI_SCREENSHOT"):
            page.screenshot(path=os.getenv("UI_SCREENSHOT"))
        confirm.click()
        expect(page.get_by_role("link",name="Track order")).to_be_visible(timeout=25000)
        expect(idea).to_be_visible(timeout=25000)
        expect(page.get_by_text("order something spicy vegetarian under ₹300 that arrives in 30 minutes, no peanuts",exact=True)).to_be_visible()
        page.get_by_text("New order · Quick ideas",exact=True).click()
        expect(idea).not_to_be_visible()
        page.get_by_text("New order · Quick ideas",exact=True).click()
        expect(idea).to_be_visible()
        orders=page.request.get(url+"/api/orders",headers=headers).json()["orders"]
        assert len(orders)==1 and orders[0]["cart"]["total"]==cart["total"]
        page.get_by_role("link",name="Track order").click()
        expect(page.get_by_role("heading",name=re.compile("Order #"))).to_be_visible()
        page.get_by_role("button",name="Cancel order").click()
        page.get_by_role("button",name="Cancel order",exact=True).click()
        expect(page.get_by_role("heading",name=re.compile("Cancelled"))).to_be_visible(timeout=15000)
        page.get_by_role("link",name="Order food").click()
        send("order 10 masala dosa")
        expect(page.get_by_role("heading",name="Check your order")).to_be_visible(timeout=25000)
        expect(confirm).to_be_enabled(timeout=25000)
        big=page.request.get(url+"/api/cart",headers=headers).json()
        assert big["total"]>2000, big
        confirm.click()
        second=page.get_by_role("button",name=re.compile("Approve extra spend"))
        expect(second).to_be_enabled(timeout=25000)
        assert len(page.request.get(url+"/api/orders",headers=headers).json()["orders"])==1
        second.click()
        expect(page.get_by_role("heading",name="Your cart")).to_be_visible(timeout=25000)
        assert len(page.request.get(url+"/api/orders",headers=headers).json()["orders"])==2
        expect(idea).to_be_visible(timeout=25000)
        idea.click()
        expect(page.get_by_text("Veg dinner for two under ₹400",exact=True)).to_be_visible()
        expect(page.get_by_role("heading",name="Check your order")).to_be_visible(timeout=25000)
        expect(confirm).to_be_enabled(timeout=25000)
        assert len(page.request.get(url+"/api/orders",headers=headers).json()["orders"])==2
        page.get_by_role("link",name="My orders").click()
        expect(page.get_by_role("heading",name="My orders")).to_be_visible()
        page.get_by_role("button",name="Log out").click()
        expect(page.get_by_role("heading",name="Log in")).to_be_visible()
        assert not errors,errors
        browser.close()
        print("Browser smoke PASS: signup, profile, real chat, constraints, preview, explicit confirmation, tracking, cancellation, high-value double approval, reusable quick ideas, history, logout.")

if __name__=="__main__":
    assert (ROOT/"frontend"/"dist"/"index.html").exists(),"Build frontend first (npm run build)."
    with live_server() as url:run(url)
