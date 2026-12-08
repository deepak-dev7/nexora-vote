"""Exercise the actual UI in Edge and capture screenshots with fictional data only."""
import argparse
import secrets
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread

from playwright.sync_api import expect, sync_playwright
from waitress import create_server

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import create_app
from run import prepare


def run(output, pdf_output, address):
    outside = []
    errors = []
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="msedge", headless=True)
        context = browser.new_context(viewport={"width": 1440, "height": 1000}, device_scale_factor=1)

        def local_only(route):
            if route.request.url.startswith(address + "/") or route.request.url.startswith("data:"):
                route.continue_()
            else:
                outside.append(route.request.url)
                route.abort()

        context.route("**/*", local_only)
        page = context.new_page()
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(address, wait_until="networkidle")
        expect(page.get_by_role("heading", name="Workspace setup")).to_be_visible()
        page.screenshot(path=output / "first-launch.png", full_page=True, animations="disabled")
        page.get_by_label("Organization name").fill("Fictional college")
        page.get_by_label("Username").fill("demo-admin")
        password = secrets.token_urlsafe(24)
        page.locator('input[name="password"]').fill(password)
        page.get_by_label("Confirm password").fill(password)
        page.get_by_role("checkbox", name="Use a fictional demo workspace").check()
        page.get_by_role("button", name="Create workspace").click()
        expect(page.get_by_role("heading", name="Operations overview")).to_be_visible()
        expect(page.get_by_role("heading", name="Student Council Election")).to_be_visible()
        expect(page.locator(".metric").filter(has_text="Registered voters").locator("strong")).to_have_text("30")
        page.get_by_label("Analytics chart", exact=True).select_option("verification")
        expect(page.locator("[data-chart-caption]")).to_have_text("Successful verification checks")
        page.get_by_label("Analytics chart", exact=True).select_option("participation")
        page.get_by_role("button", name="Dismiss notification").click()
        page.wait_for_load_state("networkidle")
        page.evaluate("document.fonts.ready")
        assert page.evaluate("Chart.getChart(document.querySelector('[data-dashboard-chart]')).data.datasets[0].data.length === 3")
        page.screenshot(path=output / "operations-overview.png", full_page=True, animations="disabled")
        page.get_by_role("button", name="Toggle color theme").click()
        expect(page.locator("html")).to_have_attribute("data-theme", "light")
        page.get_by_role("button", name="Toggle color theme").click()

        page.get_by_role("link", name="Results & reports").click()
        page.get_by_role("link", name="View results").click()
        expect(page.get_by_role("heading", name="Campus Activities Committee")).to_be_visible()
        page.wait_for_load_state("networkidle")
        page.screenshot(path=output / "published-results.png", full_page=True, animations="disabled")
        with page.expect_download() as downloaded:
            page.get_by_role("link", name="PDF", exact=True).click()
        downloaded.value.save_as(pdf_output)

        page.get_by_role("link", name="Voter registry").click()
        page.get_by_role("link", name="Fictional Participant 30").click()
        page.get_by_role("link", name="Enroll face").click()
        expect(page.get_by_role("heading", name="Informed consent")).to_be_visible()
        page.get_by_role("checkbox", name="I am the participant").check()
        page.get_by_role("button", name="Record consent").click()
        expect(page.get_by_role("button", name="Start camera")).to_be_visible()
        for name, notice in [
            ("NotFoundError", "No camera was found."),
            ("NotAllowedError", "Camera permission denied."),
        ]:
            page.evaluate(
                """name => Object.defineProperty(navigator.mediaDevices, 'getUserMedia', {
                    configurable: true, value: () => Promise.reject(new DOMException('browser smoke test', name))
                })""", name
            )
            page.get_by_role("button", name="Start camera").click()
            expect(page.locator("[data-camera-status]")).to_contain_text(notice)

        participant = browser.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
        participant.route("**/*", local_only)
        terminal = participant.new_page()
        terminal.on("pageerror", lambda error: errors.append(str(error)))
        terminal.goto(address + "/terminal", wait_until="networkidle")
        terminal.screenshot(path=output / "voting-terminal-mobile.png", full_page=True, animations="disabled")
        assert terminal.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
        terminal.get_by_label("Open election").select_option(label="Student Council Election")
        terminal.get_by_label("Voter ID").fill("DEMO-001")
        terminal.get_by_role("button", name="Continue to verification").click()
        terminal.get_by_role("button", name="Request officer verification").click()
        code = terminal.locator(".verification-code").inner_text()
        page.get_by_role("link", name="Verification", exact=True).click()
        row = page.get_by_role("row").filter(has_text="Fictional Participant 01")
        row.get_by_role("textbox", name="Participant request code").fill(code)
        row.get_by_role("checkbox", name="I followed the verification policy").check()
        row.get_by_role("button", name="Record decision").click()
        terminal.get_by_role("link", name="Check approval").click()
        expect(terminal.get_by_role("heading", name="Student Council Election")).to_be_visible()
        assert terminal.locator('input[type="radio"]:checked').count() == 0
        terminal.get_by_role("radio", name="Avery Chen").check()
        terminal.get_by_role("button", name="Review ballot").click()
        terminal.get_by_role("button", name="Confirm and submit").click()
        expect(terminal.get_by_role("dialog")).to_be_visible()
        terminal.get_by_role("button", name="Confirm", exact=True).click()
        expect(terminal.get_by_role("heading", name="Ballot submitted.")).to_be_visible()
        expect(terminal.get_by_text("Avery Chen")).to_have_count(0)
        assert not errors, errors
        assert not outside, outside
        browser.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--screenshots", default="docs/screenshots", type=Path)
    parser.add_argument("--pdf-sample", default="tmp/pdfs/demo-results.pdf", type=Path)
    options = parser.parse_args()
    options.screenshots.mkdir(parents=True, exist_ok=True)
    options.pdf_sample.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="nexora-browser-") as temporary:
        app = create_app({"DATA_DIR": Path(temporary)})
        prepare(app)
        server = create_server(app, host="127.0.0.1", port=0, threads=4)
        worker = Thread(target=server.run, daemon=True)
        worker.start()
        try:
            run(options.screenshots, options.pdf_sample, f"http://127.0.0.1:{server.effective_port}")
        finally:
            server.close()
            worker.join(timeout=5)
            with app.app_context():
                from app.models import db
                db.engine.dispose()
    print("Edge smoke test passed; all page requests stayed on localhost.")


if __name__ == "__main__":
    main()
