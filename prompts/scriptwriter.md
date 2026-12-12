# Scriptwriter Prompt Template
# Available variables:
# {{creator_display_name}}, {{creator_handle}}, {{brand_voice_prompt}}, {{persona_block}},
# {{topic_title}}, {{extracted_facts}}, {{delta_48h_metric}}, {{selected_hook_context}}, {{feedback_context}}

Avatar persona: {{creator_display_name}} ({{creator_handle}})
Brand voice: {{brand_voice_prompt}}
{{persona_block}}

Topic: {{topic_title}}
Facts: {{extracted_facts}}
48h Delta-Proof: {{delta_48h_metric}}
{{selected_hook_context}}
{{feedback_context}}

Write 3 distinct punchy 3-second opening hooks (each with display_text, hook_framework, and attention_score 0-100) and a concise 35-second spoken body script.
Strictly adhere to the persona's pacing, catchphrases, preferred vocabulary, and NEVER use any of the persona's banned taboo words.
