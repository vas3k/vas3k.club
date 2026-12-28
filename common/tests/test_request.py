from django.test import RequestFactory, SimpleTestCase, TestCase

from common.request import browser_from_useragent, parse_ip_address


class TestParseIPAddress(SimpleTestCase):
    def test_falls_back_to_remote_addr_without_real_ip(self):
        request = RequestFactory().get(
            "/",
            REMOTE_ADDR="192.0.2.1",
            HTTP_X_FORWARDED_FOR="192.0.2.3",
            HTTP_CF_CONNECTING_IP="192.0.2.4",
        )
        self.assertEqual(parse_ip_address(request), "192.0.2.1")
        request.META["HTTP_X_REAL_IP"] = ""
        self.assertEqual(parse_ip_address(request), "192.0.2.1")

    def test_real_ip_takes_priority(self):
        for ip in ("203.0.113.10", "2001:db8::1"):
            request = RequestFactory().get("/", HTTP_X_REAL_IP=ip)
            self.assertEqual(parse_ip_address(request), ip)

    def test_rejects_invalid_or_multiple_addresses(self):
        for invalid in ("invalid", "192.0.2.1, 192.0.2.2"):
            request = RequestFactory().get("/", HTTP_X_REAL_IP=invalid)
            self.assertEqual(parse_ip_address(request), "0.0.0.0")


class TestBrowserFromUseragent(TestCase):
    def test_returns_none_without_useragent(self):
        self.assertIsNone(browser_from_useragent(None))
        self.assertIsNone(browser_from_useragent(""))

    def test_parses_chrome(self):
        ua = (
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        )
        self.assertEqual(browser_from_useragent(ua), "Chrome 120")

    def test_parses_edge_before_chrome(self):
        ua = (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36 Edg/120.0.0.0"
        )
        self.assertEqual(browser_from_useragent(ua), "Edge 120")

    def test_parses_firefox(self):
        ua = "Mozilla/5.0 (X11; Linux x86_64; rv:121.0) Gecko/20100101 Firefox/121.0"
        self.assertEqual(browser_from_useragent(ua), "Firefox 121")

    def test_parses_safari(self):
        ua = (
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_0) AppleWebKit/605.1.15 "
            "(KHTML, like Gecko) Version/17.0 Safari/605.1.15"
        )
        self.assertEqual(browser_from_useragent(ua), "Safari 17")

    def test_parses_telegram(self):
        self.assertEqual(browser_from_useragent("TelegramBot (like TwitterBot)"), "Telegram")

    def test_unknown_useragent(self):
        self.assertIsNone(browser_from_useragent("UnknownClient/1.0"))
