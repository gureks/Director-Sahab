# Design Style Video Extractor Prompt Template
# Available variables:
# {{video_url}}

Analyze the visual editing grammar of this reference short-form video: {{video_url}}.
Deconstruct:
1. Top-card framing (full-bleed vs. floating rounded press/code card over dark grid background)
2. Focal callout mechanics (yellow marker highlight sweeps, red bounding boxes, zoom-on-number pulses)
3. Typography & stat badges (condensed uppercase sans-serif badges vs. raw body text)
4. Cut pacing & transitions (average hold duration in ms, spring zoom vs. hard cut)

Return strictly valid JSON matching the StyleSkill schema (extract actual colors, typography, and motion directly from the attached video/keyframes — do NOT guess or reuse template hex codes):
{
  "name": "string",
  "slug": "string",
  "renderer": "hyperframes | remotion",
  "motion_preset": "string describing the observed motion grammar",
  "bg_hex": "dominant observed background hex color from the video frames",
  "accent_hex": "dominant observed accent/highlight hex color from the video frames",
  "text_hex": "dominant observed caption/typography hex color from the video frames",
  "font_family": "observed font family style",
  "description": "Concise visual editing breakdown observed in the video",
  "layout_rules": {
    "use_floating_media_card": true,
    "card_border_radius_px": 18,
    "max_onscreen_words": 4,
    "ken_burns_zoom_scale": 1.07,
    "callout_style": "observed callout mechanic"
  },
  "raw_markdown": "Detailed HyperFrames HTML/CSS/GSAP instructions replicating this exact observed visual style."
}