import re
import unittest
from datetime import date

from html_parser import parse_gmp_html_to_json, parse_recent_listing_html


class ParseGmpHtmlTests(unittest.TestCase):
    def test_parses_mainboard_rows_and_skips_sme_rows(self):
        html = """
        <table>
            <tr id="ipo-mainboard">
                <td><a href="https://example.com/ipo">Example IPO</a>
                    <span>Mainboard</span><div>1 Jan - 2 Jan</div>
                </td>
                <td>₹ 100</td>
                <td>₹ 1,250</td>
                <td>12.5%</td>
                <td>Listed</td>
            </tr>
            <tr id="ipo-sme">
                <td><a href="https://example.com/sme">Example SME</a>
                    <span>SME</span><div>1 Jan - 2 Jan</div>
                </td>
                <td>₹ 50</td>
                <td>₹ 10</td>
                <td>2%</td>
                <td>Listed</td>
            </tr>
        </table>
        """

        parsed = parse_gmp_html_to_json(html)

        self.assertEqual(len(parsed), 1)
        self.assertEqual(parsed[0]["company_short_name"], "Example IPO")
        self.assertEqual(parsed[0]["url"], "https://example.com/ipo")
        self.assertEqual(parsed[0]["ipo_price"], "100")
        self.assertEqual(parsed[0]["gmp"], "1250")
        self.assertEqual(parsed[0]["gmp_percent_calc"], "12.5")
        self.assertIn(parsed[0]["ipo_status"], {"Upcoming", "Open", "Closed"})
        self.assertRegex(parsed[0]["issue_open_dt"], re.compile(r"^\d{4}-\d{2}-\d{2}T00:00:00\.000Z$"))
        self.assertRegex(parsed[0]["issue_end_dt"], re.compile(r"^\d{4}-\d{2}-\d{2}T00:00:00\.000Z$"))


class ParseRecentListingHtmlTests(unittest.TestCase):
    def test_parses_recent_listing_prices_and_calculates_listing_percentage(self):
        html = """
        <section id="recent">
            <table>
                <tr>
                    <td data-label="IPO"><a href="https://example.com/ipo" class="lt-name">Example IPO</a></td>
                    <td data-label="Listed on"><time datetime="2026-12-11">11 Dec 2026</time></td>
                    <td data-label="Issue price" class="lt-num">₹250</td>
                    <td data-label="Listing price" class="lt-num">₹200</td>
                    <td data-label="Listing gain" class="lt-num">-20%</td>
                </tr>
                <tr>
                    <td data-label="IPO"><a href="https://example.com/older" class="lt-name">Older IPO</a></td>
                    <td data-label="Listed on"><time datetime="2026-12-10">10 Dec 2026</time></td>
                    <td data-label="Issue price" class="lt-num">₹100</td>
                    <td data-label="Listing price" class="lt-num">₹120</td>
                    <td data-label="Listing gain" class="lt-num">20%</td>
                </tr>
            </table>
        </section>
        <section id="past">
            <table><tr><td data-label="IPO">Older IPO</td></tr></table>
        </section>
        """

        parsed = parse_recent_listing_html(html, today=date(2026, 12, 11))

        self.assertEqual(len(parsed), 1)
        self.assertEqual(parsed[0]["company_short_name"], "Example")
        self.assertEqual(parsed[0]["listed_on"], "2026-12-11")
        self.assertEqual(parsed[0]["ipo_price"], "250")
        self.assertEqual(parsed[0]["listing_price"], "200")
        self.assertEqual(parsed[0]["listing_percentage"], -20.0)
        self.assertEqual(parsed[0]["url"], "https://example.com/ipo")


if __name__ == "__main__":
    unittest.main()
