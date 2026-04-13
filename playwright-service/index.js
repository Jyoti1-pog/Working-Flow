const express = require("express");
const cors = require("cors");
const { scrape } = require("./scraper");

const app = express();
const PORT = process.env.PORT || 4000;

app.use(cors());
app.use(express.json({ limit: "10mb" }));

app.get("/health", (_req, res) => res.json({ status: "ok" }));

/**
 * POST /scrape
 * Body: { url: string }
 *
 * Returns:
 * {
 *   html:              string,
 *   screenshot_base64: string | null,
 *   title:             string | null,
 *   meta_description:  string | null,
 *   load_status:       "ok" | "timeout" | "error"
 * }
 *
 * Matches /api/scrape-page spec (Playwright instruction #9).
 * On timeout the service still returns 200 with partial HTML and
 * load_status = "timeout" so the caller can decide how to handle it.
 */
app.post("/scrape", async (req, res) => {
  const { url } = req.body;
  if (!url) return res.status(400).json({ error: "url is required" });

  try {
    console.log(`[playwright-service] Scraping: ${url}`);
    const result = await scrape(url);

    // Always HTTP 200 — callers check load_status for soft failures
    res.json(result);
  } catch (err) {
    console.error("[playwright-service] Unexpected error:", err);
    res.status(500).json({
      error: err instanceof Error ? err.message : "Scrape failed",
      load_status: "error",
    });
  }
});

app.listen(PORT, () => {
  console.log(`[playwright-service] Running on http://localhost:${PORT}`);
});
