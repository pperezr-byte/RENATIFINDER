from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

from renati_client import (
    ensure_full_metadata_url,
    ensure_not_bot_challenge,
    normalize_renati_input,
    parse_renati_page,
)


SESSION_FILE = Path("renati_storage_state.json")


def bootstrap_session(target: str, timeout_ms: int, headed: bool) -> dict[str, object]:
    canonical_url = ensure_full_metadata_url(normalize_renati_input(target))
    with _browser_page(headed=headed, use_storage=False) as page:
        page.goto(canonical_url, wait_until="domcontentloaded", timeout=timeout_ms)
        open_full_metadata_if_present(page)
        _wait_until_ready(page, timeout_ms / 1000)
        page.context.storage_state(path=str(SESSION_FILE))
    return {"ok": True, "session_file": str(SESSION_FILE)}


def fetch_record(target: str, timeout_ms: int, headed: bool) -> dict[str, object]:
    canonical_url = normalize_renati_input(target)
    metadata_url = ensure_full_metadata_url(canonical_url)
    with _browser_page(headed=headed, use_storage=SESSION_FILE.exists()) as page:
        page.goto(metadata_url, wait_until="domcontentloaded", timeout=timeout_ms)
        open_full_metadata_if_present(page)
        _wait_until_ready(page, timeout_ms / 1000)
        html = page.content()
        page.context.storage_state(path=str(SESSION_FILE))
    ensure_not_bot_challenge(html, canonical_url)
    record = parse_renati_page(html, canonical_url)
    return {
        "ok": True,
        "record": {
            "source_url": record.source_url,
            "title": record.title,
            "authors": record.authors,
            "advisors": record.advisors,
            "keywords": record.keywords,
            "institution": record.institution,
            "publication_year": record.publication_year,
            "publication_date": record.publication_date,
            "handle_url": record.handle_url,
            "abstract": record.abstract,
            "abstract_en": record.abstract_en,
            "ordered_metadata": record.ordered_metadata,
            "raw_metadata": record.raw_metadata,
        },
    }


def _wait_until_ready(page, timeout_seconds: float) -> None:
    deadline = time.time() + timeout_seconds
    while time.time() < deadline:
        page.wait_for_load_state("domcontentloaded")
        html = page.content()
        try:
            ensure_not_bot_challenge(html, page.url)
        except ValueError:
            time.sleep(2)
            continue
        if _has_metadata_signals(html):
            return
        time.sleep(2)

    raise ValueError(
        "No se pudo confirmar una sesion util dentro del tiempo de espera. "
        "Completa la verificacion humana si aparece y vuelve a intentar."
    )


def _has_metadata_signals(html: str) -> bool:
    lowered = html.lower()
    return (
        "dc.title" in lowered
        or "dc.contributor.author" in lowered
        or "dc.description.abstract" in lowered
        or "metadata completa" in lowered
    )


def open_full_metadata_if_present(page) -> None:
    possible_selectors = [
        "text=Metadata completa",
        "button:has-text('Metadata completa')",
        "[role='tab']:has-text('Metadata completa')",
    ]
    for selector in possible_selectors:
        try:
            locator = page.locator(selector).first
            if locator.count() > 0:
                locator.click(timeout=5000)
                page.wait_for_timeout(1200)
                return
        except Exception:
            continue


class _browser_page:
    def __init__(self, headed: bool, use_storage: bool) -> None:
        self.headed = headed
        self.use_storage = use_storage
        self.playwright = None
        self.browser = None
        self.context = None
        self.page = None

    def __enter__(self):
        self.playwright = sync_playwright().start()
        self.browser = self.playwright.chromium.launch(headless=not self.headed)
        context_kwargs = {"viewport": {"width": 1440, "height": 960}}
        if self.use_storage and SESSION_FILE.exists():
            context_kwargs["storage_state"] = str(SESSION_FILE)
        self.context = self.browser.new_context(**context_kwargs)
        self.page = self.context.new_page()
        return self.page

    def __exit__(self, exc_type, exc, tb):
        if self.context:
            self.context.close()
        if self.browser:
            self.browser.close()
        if self.playwright:
            self.playwright.stop()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["bootstrap", "fetch"])
    parser.add_argument("target")
    parser.add_argument("--timeout-ms", type=int, default=90000)
    parser.add_argument("--headed", type=int, choices=[0, 1], default=1)
    args = parser.parse_args()

    try:
        if args.command == "bootstrap":
            result = bootstrap_session(args.target, args.timeout_ms, bool(args.headed))
        else:
            result = fetch_record(args.target, args.timeout_ms, bool(args.headed))
        print(json.dumps(result, ensure_ascii=False))
    except Exception as exc:
        raise SystemExit(str(exc))


if __name__ == "__main__":
    main()
