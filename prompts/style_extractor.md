# Design Style Video Extractor Prompt Template
# Available variables:
# {{video_url}}

Analyze the visual editing grammar of this reference short-form video: {{video_url}}.
Deconstruct:
1. Top-card framing (full-bleed vs. floating rounded press/code card over dark grid background)
2. Focal callout mechanics (yellow marker highlight sweeps, red bounding boxes, zoom-on-number pulses)
3. Typography & stat badges (condensed uppercase sans-serif badges vs. raw body text)
4. Cut pacing & transitions (average hold duration in ms, spring zoom vs. hard cut)

Return strictly valid JSON matching the StyleSkill schema:
{
  "name": "string",
  "slug": "string",
  "renderer": "hyperframes",
  "motion_preset": "varun-mayya-explainer",
  "palette": {"bg": "#090C12", "accent": "#F59E0B", "text": "#FFFFFF"},
  "layout_rules": {
    "use_floating_media_card": true,
    "card_border_radius_px": 18,
    "max_onscreen_words": 4,
    "ken_burns_zoom_scale": 1.07,
    "callout_style": "yellow_highlight_sweep"
  },
  "raw_markdown": "Detailed HyperFrames HTML/CSS/GSAP instructions replicating this exact visual style."
}