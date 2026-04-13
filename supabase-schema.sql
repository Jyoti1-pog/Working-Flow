-- ============================================================
-- Troopod AI Working Flow — Supabase Setup
-- Run this in your Supabase SQL Editor
-- ============================================================

-- Jobs table
CREATE TABLE IF NOT EXISTS public.jobs (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  created_at TIMESTAMPTZ DEFAULT now() NOT NULL,
  updated_at TIMESTAMPTZ DEFAULT now() NOT NULL,
  status TEXT NOT NULL DEFAULT 'queued'
    CHECK (status IN ('queued','scraping','analyzing','personalizing','complete','failed')),
  landing_page_url TEXT,
  ad_image_url TEXT,
  ad_analysis JSONB,
  page_map JSONB,
  patch_diff JSONB,
  original_html TEXT,
  personalized_html TEXT,
  screenshot_url TEXT,
  error TEXT
);

-- Auto-update updated_at on every row change
CREATE OR REPLACE FUNCTION update_updated_at()
RETURNS TRIGGER AS $$
BEGIN
  NEW.updated_at = now();
  RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER jobs_updated_at
  BEFORE UPDATE ON public.jobs
  FOR EACH ROW EXECUTE FUNCTION update_updated_at();

-- Enable Row Level Security (allow all for now; restrict in production)
ALTER TABLE public.jobs ENABLE ROW LEVEL SECURITY;

CREATE POLICY "Allow all" ON public.jobs
  FOR ALL USING (true) WITH CHECK (true);

-- Enable Realtime on jobs table
ALTER PUBLICATION supabase_realtime ADD TABLE public.jobs;

-- ============================================================
-- Storage Buckets
-- Create these in Supabase Dashboard > Storage > New Bucket
-- Or run:
-- ============================================================

-- Note: Run this in the Supabase dashboard SQL editor
-- INSERT INTO storage.buckets (id, name, public)
-- VALUES ('screenshots', 'screenshots', true);

-- INSERT INTO storage.buckets (id, name, public)
-- VALUES ('ad-images', 'ad-images', true);
