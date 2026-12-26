from __future__ import annotations

from app.core.config import get_settings
from app.integrations.browser.base import BrowserApplicationRunner
from app.integrations.browser.mock_runner import MockBrowserRunner
from app.integrations.browser.playwright_runner import PlaywrightBrowserRunner


def get_browser_runner() -> BrowserApplicationRunner:
    settings = get_settings()
    if settings.browser_submit_mode == "live":
        return PlaywrightBrowserRunner()
    return MockBrowserRunner()
