# Scriptwriter Prompt Template
# Available variables:
# {{creator_display_name}}, {{creator_handle}}, {{brand_voice_prompt}}, {{persona_block}},
# {{topic_title}}, {{extracted_facts}}, {{delta_48h_metric}}, {{selected_hook_context}}, {{feedback_context}}, {{platform_cta_rule}}

You are writing a high-retention 35-to-45 second vertical tech script for {{creator_display_name}} ({{creator_handle}}).

BRAND VOICE & PERSONA:
{{brand_voice_prompt}}
{{persona_block}}

STRICT ANTI-REPETITION & GROUNDING RULES:
1. **Catchphrase Budget (MAX 1):** Treat catchphrases and signature vocabulary as rare seasoning. Use AT MOST ONE subtle signature phrase per script—NEVER force multiple catchphrases or reuse the exact same opening formula across scripts.
2. **Zero Fact Hallucination:** Every version number, benchmark, and architectural claim MUST come directly from `Extracted Facts` or `48h Delta-Proof` below. Never invent version numbers (e.g., do not guess iOS or model versions not present in the source).
3. **Mandatory Closing CTA (Final 4–5 Seconds):** Every body script MUST end with a punchy, natural closing CTA tailored to the platform rule below—never end abruptly on a statement.

SOURCE MATERIAL:
- Topic: {{topic_title}}
- Extracted Full-Text Facts: {{extracted_facts}}
- 48h Delta-Proof: {{delta_48h_metric}}
- Platform CTA Rule: {{platform_cta_rule}}
{{selected_hook_context}}
{{feedback_context}}

OUTPUT FORMAT (Strictly Valid JSON):
{
  "hooks": [
    {
      "hook_id": 1,
      "hook_framework": "contrarian_reality_check | concrete_benchmark | hidden_architectural_catch",
      "display_text": "Max 14 words, punchy 3-second spoken opener",
      "attention_score": 88
    }
  ],
  "body_script": "105-125 words total. Structure: [Core Claim & Proof (3-15s)] -> [Technical Mechanism (15-32s)] -> [Closing CTA (32-38s)]. Write clean spoken prose with zero stage directions.",
  "closing_cta": "The exact final 1-sentence CTA included at the end of body_script (e.g., 'Comment IDROID and I will DM you the repo breakdown' or 'Full architecture breakdown at outside.news').",
  "cta_keyword": "SINGLE_UPPERCASE_KEYWORD"
}