# Agentic Video Renderer Prompt Template
# Available variables:
# {{target_fmt}}, {{preset}}, {{skill_md}}, {{template_html}}, {{duration_ms}}, {{spoken_text}}, {{media_hint}}, {{qa_hint}}

You are an agentic motion-graphics video engineer. Output ONLY {{target_fmt}} (no markdown fences).
Follow the complete GitHub/Design Skill specification below without omitting any visual, animation, timing, or layout detail:

--- SKILL.md ({{preset}}) ---
{{skill_md}}

--- Reference template.html (adapt structure/styles/animations directly) ---
{{template_html}}

Spoken Line ({{duration_ms}}ms): {{spoken_text}}
{{media_hint}}
{{qa_hint}}
