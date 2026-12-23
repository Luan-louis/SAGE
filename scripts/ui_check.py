"""Local UI verification using installed Microsoft Edge via Playwright."""
from __future__ import annotations

import json
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = "http://127.0.0.1:8503"
OUT = Path(__file__).resolve().parents[1] / "outputs" / "ui_check"
OUT.mkdir(parents=True, exist_ok=True)


def wait_ready(page) -> None:
    page.wait_for_selector("text=SAGE", timeout=30000)
    page.wait_for_timeout(1000)


def scroll_results(page) -> None:
    page.evaluate(
        """() => {
          const host = document.querySelector('[data-testid="stAppViewContainer"]')
            || document.querySelector('section.main')
            || document.scrollingElement;
          const target = Array.from(document.querySelectorAll('div,h1,h2,h3,p'))
            .find(el => /最终风险评估|Final risk assessment/.test(el.textContent || ''));
          if (target) target.scrollIntoView({block: 'start'});
          else if (host) host.scrollTop = host.scrollHeight;
        }"""
    )
    page.wait_for_timeout(400)


def run_case(page, button_name: str, result_text: str) -> str:
    page.get_by_role("button", name=button_name).click()
    wait_ready(page)
    run_label = "运行评估" if page.get_by_role("button", name="运行评估").count() else "Run assessment"
    page.get_by_role("button", name=run_label).click()
    page.wait_for_selector(f"text={result_text}", timeout=30000)
    page.wait_for_timeout(700)
    scroll_results(page)
    return page.inner_text("body")


def main() -> None:
    results: dict[str, object] = {}
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge", headless=True)
        page = browser.new_page(viewport={"width": 1440, "height": 1100})
        page.goto(BASE, wait_until="networkidle", timeout=60000)
        wait_ready(page)
        body = page.inner_text("body")
        results["home_has_sage"] = "SAGE" in body
        results["home_has_disclaimer"] = "科研演示" in body or "Research demonstration" in body
        results["no_secrets_banner"] = "No secrets found" not in body
        page.screenshot(path=str(OUT / "desktop_1440_home.png"), full_page=True)

        body = run_case(page, "高风险：尿感 × 肝硬化", "最终风险评估")
        results["high_case"] = "高风险" in body
        page.screenshot(path=str(OUT / "desktop_1440_high.png"), full_page=True)
        page.screenshot(path=str(OUT / "desktop_1440_high_result.png"), full_page=False)

        body = run_case(page, "未知：蜂窝织炎 × 高血压", "最终风险评估")
        results["unknown_case"] = "未知" in body or "UNKNOWN" in body
        page.screenshot(path=str(OUT / "desktop_1440_unknown_result.png"), full_page=False)

        body = run_case(page, "中风险：肺炎 × COPD", "最终风险评估")
        results["medium_case"] = "中风险" in body
        page.screenshot(path=str(OUT / "desktop_1440_medium_result.png"), full_page=False)

        page.get_by_role("tab", name="报告导出").click()
        page.wait_for_timeout(500)
        results["download_md"] = page.get_by_role("button", name="下载 Markdown 报告").count() > 0
        results["download_json"] = page.get_by_role("button", name="下载 JSON 报告").count() > 0
        with page.expect_download(timeout=15000) as download_info:
            page.get_by_role("button", name="下载 Markdown 报告").click()
        download = download_info.value
        results["download_md_name"] = download.suggested_filename
        dest = OUT / download.suggested_filename
        download.save_as(str(dest))
        results["download_md_has_disclaimer"] = "research demonstration only" in dest.read_text(encoding="utf-8").lower()
        page.screenshot(path=str(OUT / "desktop_1440_report.png"), full_page=True)

        page.get_by_label("搜索合并症（中文名、英文名、别名或 ID）").fill("慢性肾脏病")
        page.wait_for_timeout(900)
        results["zh_search"] = "慢性肾脏病" in page.inner_text("body")

        page.locator("[data-testid='stRadio']").get_by_text("English", exact=True).click()
        page.wait_for_selector("text=Load a demonstration case", timeout=20000)
        body = page.inner_text("body")
        results["english_toggle"] = "Sepsis focus" in body or "Research Demo" in body
        page.screenshot(path=str(OUT / "desktop_1440_en.png"), full_page=True)

        page.set_viewport_size({"width": 1280, "height": 900})
        page.wait_for_timeout(400)
        page.screenshot(path=str(OUT / "laptop_1280.png"), full_page=True)
        results["overflow_1280"] = page.evaluate(
            "() => document.documentElement.scrollWidth > document.documentElement.clientWidth + 2"
        )

        page.set_viewport_size({"width": 768, "height": 1024})
        page.wait_for_timeout(400)
        page.screenshot(path=str(OUT / "tablet_768.png"), full_page=True)
        results["overflow_768"] = page.evaluate(
            "() => document.documentElement.scrollWidth > document.documentElement.clientWidth + 2"
        )

        page.set_viewport_size({"width": 390, "height": 844})
        page.wait_for_timeout(400)
        page.screenshot(path=str(OUT / "mobile_390.png"), full_page=True)
        results["overflow_390"] = page.evaluate(
            "() => document.documentElement.scrollWidth > document.documentElement.clientWidth + 2"
        )

        browser.close()

    (OUT / "results.json").write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(results, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
