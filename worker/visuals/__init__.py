"""Visual Waterfall, Agentic HyperFrames/Remotion Renderer, Vision QA, and Segment Processor."""

from visuals.agentic_renderer import (
    ALL_STYLE_PRESETS,
    HYPERFRAMES_PRESETS,
    REMOTION_PRESETS,
    RenderResult,
    build_hyperframes_html,
    build_remotion_tsx,
    render_agentic_segment,
    select_renderer,
)
from visuals.segment_processor import (
    TARGET_HEIGHT,
    TARGET_WIDTH,
    build_segment_ffmpeg_command,
    process_uploaded_segment,
)
from visuals.vision_qa import (
    VisionQAResult,
    analyze_frame_with_gemini,
    build_midpoint_ffmpeg_command,
    compute_frame_stats,
    extract_middle_frame,
    run_vision_qa,
)
from visuals.waterfall import (
    WaterfallResolution,
    apply_micropacing,
    capture_playwright_highlighted_screenshot,
    resolve_segment_visual,
    subdivide_segment_for_micropacing,
)

__all__ = [
    "ALL_STYLE_PRESETS",
    "HYPERFRAMES_PRESETS",
    "REMOTION_PRESETS",
    "RenderResult",
    "TARGET_HEIGHT",
    "TARGET_WIDTH",
    "VisionQAResult",
    "WaterfallResolution",
    "analyze_frame_with_gemini",
    "apply_micropacing",
    "build_hyperframes_html",
    "build_midpoint_ffmpeg_command",
    "build_remotion_tsx",
    "build_segment_ffmpeg_command",
    "capture_playwright_highlighted_screenshot",
    "compute_frame_stats",
    "extract_middle_frame",
    "process_uploaded_segment",
    "render_agentic_segment",
    "resolve_segment_visual",
    "run_vision_qa",
    "select_renderer",
    "subdivide_segment_for_micropacing",
]
