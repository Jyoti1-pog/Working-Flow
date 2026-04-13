const { chromium } = require("playwright");

// ─── Stealth headers ─────────────────────────────────────────────────────────
const STEALTH_HEADERS = {
  "User-Agent":
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
  "Accept-Language": "en-US,en;q=0.9",
  "Accept-Encoding": "gzip, deflate, br",
  Accept:
    "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,image/apng,*/*;q=0.8",
  "Sec-Fetch-Dest": "document",
  "Sec-Fetch-Mode": "navigate",
  "Sec-Fetch-Site": "none",
  "Upgrade-Insecure-Requests": "1",
};

// ─── Blocked domains (ads, trackers, analytics) ───────────────────────────────
// Scraper instruction #8: block ads, trackers, analytics scripts
const BLOCKED_DOMAINS = [
  "googletagmanager.com",
  "google-analytics.com",
  "analytics.google.com",
  "doubleclick.net",
  "googlesyndication.com",
  "adservice.google.com",
  "facebook.com/tr",
  "connect.facebook.net",
  "hotjar.com",
  "clarity.ms",
  "segment.com",
  "mixpanel.com",
  "amplitude.com",
  "intercom.io",
  "crisp.chat",
  "hubspot.com",
  "hs-analytics.net",
  "mouseflow.com",
  "fullstory.com",
  "logrocket.com",
  "heap.io",
  "kissmetrics.com",
  "optimizely.com",
  "ads.twitter.com",
  "static.ads-twitter.com",
  "analytics.tiktok.com",
  "sc-static.net",
  "snapchat.com",
  "outbrain.com",
  "taboola.com",
  "adroll.com",
  "criteo.com",
  "amazon-adsystem.com",
];

// ─── Resource types to always abort ──────────────────────────────────────────
const BLOCKED_RESOURCE_TYPES = ["font", "media", "websocket"];

/**
 * Scrapes a URL using Playwright and returns full HTML, screenshot, title,
 * meta description, and a load_status flag.
 *
 * Scraper instructions:
 * 1. Launch Chromium in headless mode                          ✓
 * 2. Set viewport to 1440x900 (desktop)                       ✓
 * 3. Navigate to target URL and wait for networkidle           ✓
 * 4. Take a full-page screenshot (PNG)                         ✓
 * 5. Extract: full outer HTML, page title, meta description    ✓
 * 6. Scroll to bottom to trigger lazy-loaded content           ✓
 * 7. Timeout: 15s max. On timeout, return partial HTML + flag  ✓
 * 8. Block: ads, trackers, analytics scripts                   ✓
 * 9. Return: { html, screenshot_base64, title, meta_description, load_status } ✓
 *
 * @param {string} url
 * @returns {Promise<{
 *   html: string,
 *   screenshot_base64: string | null,
 *   title: string | null,
 *   meta_description: string | null,
 *   load_status: "ok" | "timeout" | "error"
 * }>}
 */
async function scrape(url) {
  // Scraper instruction #7: 15s max navigation timeout
  const NAVIGATION_TIMEOUT = 15_000;

  const browser = await chromium.launch({
    headless: true,
    args: [
      "--no-sandbox",
      "--disable-setuid-sandbox",
      "--disable-blink-features=AutomationControlled",
      "--disable-infobars",
      "--disable-dev-shm-usage",
    ],
  });

  let load_status = "ok";

  try {
    // Scraper instruction #2: viewport 1440x900
    const context = await browser.newContext({
      extraHTTPHeaders: STEALTH_HEADERS,
      viewport: { width: 1440, height: 900 },
      deviceScaleFactor: 1,
    });

    // Mask automation flags
    await context.addInitScript(() => {
      Object.defineProperty(navigator, "webdriver", { get: () => false });
    });

    const page = await context.newPage();

    // Scraper instructions #8: block ads, trackers, analytics + resource types
    await page.route("**/*", (route) => {
      const type = route.request().resourceType();
      const reqUrl = route.request().url();

      // Abort blocked resource types
      if (BLOCKED_RESOURCE_TYPES.includes(type)) {
        return route.abort();
      }

      // Abort requests to ad/tracker/analytics domains
      if (BLOCKED_DOMAINS.some((domain) => reqUrl.includes(domain))) {
        return route.abort();
      }

      return route.continue();
    });

    // Scraper instruction #3: navigate and wait for networkidle
    // Scraper instruction #7: 15s timeout — on timeout return partial HTML
    try {
      await page.goto(url, {
        waitUntil: "networkidle",
        timeout: NAVIGATION_TIMEOUT,
      });
    } catch (navErr) {
      // Distinguish timeout from hard error
      if (
        navErr instanceof Error &&
        (navErr.message.includes("Timeout") || navErr.message.includes("timeout"))
      ) {
        load_status = "timeout";
        console.warn(`[scraper] Navigation timeout for ${url} — returning partial HTML`);
        // Fall through: still grab whatever is loaded
      } else {
        throw navErr;
      }
    }

    // Wait for body to be present (best-effort after timeout path)
    try {
      await page.waitForSelector("body", { timeout: 3000 });
    } catch {
      // body never appeared — return minimal response
    }

    // Scraper instruction #6: scroll to bottom to trigger lazy-loaded content
    await page.evaluate(async () => {
      await new Promise((resolve) => {
        let totalHeight = 0;
        const distance = 400;
        const timer = setInterval(() => {
          window.scrollBy(0, distance);
          totalHeight += distance;
          if (totalHeight >= document.body.scrollHeight) {
            clearInterval(timer);
            resolve();
          }
        }, 80);
        // Safety cap: max 4 seconds of scrolling
        setTimeout(() => { clearInterval(timer); resolve(); }, 4000);
      });
    }).catch(() => {}); // Swallow errors silently — scroll is best-effort

    // Scroll back to top for a clean screenshot
    await page.evaluate(() => window.scrollTo(0, 0)).catch(() => {});

    // Scraper instruction #5: extract full HTML, title, meta description
    const html = await page.content();

    const title = await page.title().catch(() => null);

    const meta_description = await page
      .evaluate(() => {
        const el =
          document.querySelector('meta[name="description"]') ||
          document.querySelector('meta[property="og:description"]');
        return el ? el.getAttribute("content") : null;
      })
      .catch(() => null);

    // Scraper instruction #4: full-page screenshot (PNG)
    const screenshotBuffer = await page
      .screenshot({ fullPage: true, type: "png" })
      .catch(() => null);
    const screenshot_base64 = screenshotBuffer
      ? screenshotBuffer.toString("base64")
      : null;

    await context.close();

    // Scraper instruction #9: return shape
    return {
      html,
      screenshot_base64,
      title,
      meta_description,
      load_status,
    };
  } catch (err) {
    // Hard error path
    console.error("[scraper] Fatal error:", err);
    return {
      html: "",
      screenshot_base64: null,
      title: null,
      meta_description: null,
      load_status: "error",
    };
  } finally {
    await browser.close();
  }
}

module.exports = { scrape };
