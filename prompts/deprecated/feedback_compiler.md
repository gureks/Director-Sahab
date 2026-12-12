# Instructional Feedback Compiler Prompt Template
# Available variables:
# {{raw_feedback}}, {{creator_handle}}, {{current_speech_rate}}, {{phonetic_dictionary}}

Parse this director feedback into structured execution directives:
Avatar: {{creator_handle}}
Current speech rate: {{current_speech_rate}}
Current phonetic dictionary: {{phonetic_dictionary}}
Feedback: {{raw_feedback}}

Return structured directives (SET_SPEECH_RATE, UPSERT_PHONETIC_RULE, REPLACE_SEGMENT_VISUAL, REWRITE_SCRIPT_TONE) and choose rerun_from_stage (SCRIPT_REVIEW, VOICE_AUDITION, STORYBOARD_VISUALS).
