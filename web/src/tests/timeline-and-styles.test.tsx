import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import {
  StyleLabClient,
  type StyleLabJob,
  type StyleSkill,
} from "@/components/timeline/StyleLabClient";
import {
  TimelineEditor,
  type AlternativeCandidate,
  type TimelineSegment,
} from "@/components/timeline/TimelineEditor";

const SEEDED_STYLES: StyleSkill[] = [
  {
    id: "style-1",
    workspace_id: "ws-1",
    name: "zachdfilms",
    origin_type: "builtin",
    source_url: "https://github.com/maverickmaltin/claude-animate-skills",
    style_spec: {
      renderer: "hyperframes",
      description: "Photoreal 3D what-if explainer.",
      motion_preset: "zoom_3d_dramatic",
      palette: { bg: "#0B0D14", accent: "#F59E0B", text: "#FFFFFF" },
      typography: { font_family: "Impact, Inter, sans-serif", weight: 900 },
    },
  },
  {
    id: "style-2",
    workspace_id: "ws-1",
    name: "minimal-graphics",
    origin_type: "builtin",
    source_url: "https://github.com/maverickmaltin/claude-animate-skills",
    style_spec: {
      renderer: "hyperframes",
      description: "Clean geometric shapes.",
      motion_preset: "slide_minimal_dot",
      palette: { bg: "#0F172A", accent: "#38BDF8", text: "#F8FAFC" },
      typography: { font_family: "Inter, sans-serif", weight: 600 },
    },
  },
  {
    id: "style-3",
    workspace_id: "ws-1",
    name: "stick-figure",
    origin_type: "builtin",
    source_url: null,
    style_spec: {
      renderer: "hyperframes",
      motion_preset: "stick_figure_dialogue",
      palette: { bg: "#FEFCE8", accent: "#EF4444", text: "#111827" },
      typography: { font_family: "Comic Neue, sans-serif", weight: 700 },
    },
  },
  {
    id: "style-4",
    workspace_id: "ws-1",
    name: "breakdown",
    origin_type: "builtin",
    source_url: null,
    style_spec: {
      renderer: "remotion",
      motion_preset: "exploded_callout_3d",
      palette: { bg: "#09090B", accent: "#10B981", text: "#E2E8F0" },
      typography: { font_family: "JetBrains Mono, monospace", weight: 700 },
    },
  },
  {
    id: "style-5",
    workspace_id: "ws-1",
    name: "map-route",
    origin_type: "builtin",
    source_url: null,
    style_spec: {
      renderer: "remotion",
      motion_preset: "map_pin_arc",
      palette: { bg: "#020617", accent: "#22C55E", text: "#FFFFFF" },
      typography: { font_family: "Inter, sans-serif", weight: 700 },
    },
  },
  {
    id: "style-6",
    workspace_id: "ws-1",
    name: "graph",
    origin_type: "builtin",
    source_url: null,
    style_spec: {
      renderer: "remotion",
      motion_preset: "animated_chart_reveal",
      palette: { bg: "#0B1120", accent: "#8B5CF6", text: "#F8FAFC" },
      typography: { font_family: "JetBrains Mono, sans-serif", weight: 700 },
    },
  },
];

const SAMPLE_JOBS: StyleLabJob[] = [
  {
    id: "job-100",
    creator_handle: "@gurek.work",
    topic_title: "How GPUs Parallelize Attention",
    stage: "STORYBOARD_VISUALS",
    ordered_style_skill_ids: ["style-1"],
  },
];

const SAMPLE_SEGMENTS: TimelineSegment[] = [
  {
    id: "seg-1",
    job_id: "job-100",
    revision_number: 1,
    line_index: 0,
    spoken_text: "First we split the matrix into tiles.",
    start_ms: 0,
    end_ms: 1500,
    asset_type: "hyperframes",
    asset_storage_key: "visuals/job-100/seg_0.mp4",
    applied_style_id: "style-1",
    motion_preset: "zoom_3d_dramatic",
  },
  {
    id: "seg-2",
    job_id: "job-100",
    revision_number: 1,
    line_index: 1,
    spoken_text: "Then each core computes softmax locally.",
    start_ms: 1500,
    end_ms: 3000,
    asset_type: "stock_openverse",
    asset_storage_key: "visuals/job-100/seg_1.jpg",
    applied_style_id: null,
    motion_preset: "ken_burns",
  },
];

describe("StyleLabClient", () => {
  const fetchMock = vi.fn();

  beforeEach(() => {
    fetchMock.mockReset();
    vi.stubGlobal("fetch", fetchMock);
  });

  afterEach(() => {
    cleanup();
    vi.unstubAllGlobals();
  });

  it("renders all 6 claude-animate-skills in Style Library", () => {
    render(
      <StyleLabClient
        initialStyles={SEEDED_STYLES}
        initialJobs={SAMPLE_JOBS}
        accessToken="tok"
      />
    );

    const grid = screen.getByTestId("style-library-grid");
    for (const name of [
      "zachdfilms",
      "minimal-graphics",
      "stick-figure",
      "breakdown",
      "map-route",
      "graph",
    ]) {
      expect(within(grid).getByText(name)).toBeTruthy();
    }
  });

  it("imports a SKILL.md spec and extracts from reference video URL", async () => {
    fetchMock.mockImplementation(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/api/v1/styles/import")) {
        return new Response(
          JSON.stringify({
            id: "style-imported",
            workspace_id: "ws-1",
            name: "neon-grid",
            origin_type: "imported_skill",
            source_url: null,
            style_spec: {
              renderer: "hyperframes",
              motion_preset: "custom_skill_motion",
              palette: { bg: "#111111", accent: "#00FFAA", text: "#FFFFFF" },
              typography: { font_family: "Inter, sans-serif" },
            },
          }),
          { status: 201 }
        );
      }
      if (url.endsWith("/api/v1/styles/extract-from-video")) {
        return new Response(
          JSON.stringify({
            id: "style-extracted",
            workspace_id: "ws-1",
            name: "Extracted Fast Cut",
            origin_type: "extracted_video",
            source_url: "https://youtube.com/watch?v=abc123",
            style_spec: {
              renderer: "remotion",
              motion_preset: "kinetic_cut_1_5s",
              palette: { bg: "#09090B", accent: "#F59E0B", text: "#FFFFFF" },
              typography: { font_family: "Inter, sans-serif" },
            },
          }),
          { status: 201 }
        );
      }
      return new Response("{}", { status: 404 });
    });

    render(
      <StyleLabClient
        initialStyles={SEEDED_STYLES}
        initialJobs={SAMPLE_JOBS}
        initialTab="import"
        accessToken="tok"
      />
    );

    fireEvent.change(screen.getByLabelText("Style Name"), {
      target: { value: "neon-grid" },
    });
    fireEvent.change(screen.getByLabelText("SKILL.md / CSS / HyperFrames Spec"), {
      target: { value: "background: #111111; color: #00FFAA;" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Import Style Skill/i }));

    await waitFor(() => {
      expect(screen.getByText("neon-grid")).toBeTruthy();
    });

    fireEvent.click(screen.getByRole("tab", { name: /Extract from Video/i }));
    fireEvent.change(screen.getByLabelText("Reference Video URL"), {
      target: { value: "https://youtube.com/watch?v=abc123" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Extract Style Profile/i }));

    await waitFor(() => {
      expect(screen.getByText("Extracted Fast Cut")).toBeTruthy();
    });
  });

  it("reorders ordered_style_skill_ids in Multi-Style Stacker and saves", async () => {
    fetchMock.mockResolvedValue(
      new Response(
        JSON.stringify({
          job_id: "job-100",
          ordered_style_skill_ids: ["style-2", "style-1"],
        }),
        { status: 200 }
      )
    );

    render(
      <StyleLabClient
        initialStyles={SEEDED_STYLES}
        initialJobs={SAMPLE_JOBS}
        initialTab="stack"
        accessToken="tok"
      />
    );

    fireEvent.click(screen.getByRole("button", { name: /Add minimal-graphics to stack/i }));
    fireEvent.click(screen.getByRole("button", { name: /Move minimal-graphics up/i }));
    fireEvent.click(screen.getByRole("button", { name: /Save Style Stack/i }));

    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(
        expect.stringContaining("/api/v1/styles/jobs/job-100/stack"),
        expect.objectContaining({
          method: "PATCH",
          body: JSON.stringify({ ordered_style_skill_ids: ["style-2", "style-1"] }),
        })
      );
    });
  });
});

describe("TimelineEditor", () => {
  const fetchMock = vi.fn();

  beforeEach(() => {
    fetchMock.mockReset();
    vi.stubGlobal("fetch", fetchMock);
  });

  afterEach(() => {
    cleanup();
    vi.unstubAllGlobals();
  });

  it("shows only the active segment in preview pane, supports pointer resize, and renders AssetActions per segment", async () => {
    fetchMock.mockImplementation(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/api/v1/jobs/job-100/segments")) {
        return new Response(JSON.stringify(SAMPLE_SEGMENTS), { status: 200 });
      }
      return new Response("{}", { status: 200 });
    });

    render(<TimelineEditor jobId="job-100" accessToken="tok" />);

    await waitFor(() => {
      expect(screen.getByTestId("timeline-editor")).toBeTruthy();
    });

    const previewPane = screen.getByTestId("timeline-preview-pane");
    expect(within(previewPane).getByText("0ms - 1500ms")).toBeTruthy();
    expect(within(previewPane).queryByText("1500ms - 3000ms")).toBeNull();

    // Click second segment -> preview pane switches to ONLY segment 2
    fireEvent.click(screen.getByTestId("timeline-segment-row-1"));
    expect(within(previewPane).getByText("1500ms - 3000ms")).toBeTruthy();
    expect(within(previewPane).queryByText("0ms - 1500ms")).toBeNull();

    // Pointer-event resize handle adjusts scroll container height
    const handle = screen.getByTestId("timeline-resize-handle");
    const scrollContainer = screen.getByTestId("timeline-scroll-container");
    expect(scrollContainer.style.height).toBe("380px");
    const downEv = new MouseEvent("pointerdown", { bubbles: true, clientY: 100 });
    const moveEv = new MouseEvent("pointermove", { bubbles: true, clientY: 180 });
    const upEv = new MouseEvent("pointerup", { bubbles: true, clientY: 180 });
    fireEvent(handle, downEv);
    fireEvent(handle, moveEv);
    fireEvent(handle, upEv);
    expect(scrollContainer.style.height).toBe("460px");

    // AssetActions rendered on every segment asset + preview
    expect(screen.getAllByRole("link", { name: /Direct Download/i }).length).toBeGreaterThanOrEqual(2);
    expect(screen.getAllByRole("button", { name: /Native Share/i }).length).toBeGreaterThanOrEqual(2);
  });

  it("supports inline dialogue edit, alternatives swap, and drag-and-drop upload", async () => {
    const alts: AlternativeCandidate[] = [
      {
        id: "openverse-99",
        source: "openverse",
        title: "GPU Cluster Visualization",
        preview_url: "https://example.com/gpu-thumb.jpg",
        download_url: "https://example.com/gpu-full.jpg",
        asset_type: "stock_openverse",
      },
    ];

    fetchMock.mockImplementation(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.endsWith("/api/v1/jobs/job-100/segments") && (!init || !init.method)) {
        return new Response(JSON.stringify(SAMPLE_SEGMENTS), { status: 200 });
      }
      if (url.endsWith("/api/v1/jobs/job-100/segments/0") && init?.method === "PATCH") {
        const body = JSON.parse(String(init.body));
        return new Response(
          JSON.stringify({ ...SAMPLE_SEGMENTS[0], ...body }),
          { status: 200 }
        );
      }
      if (url.endsWith("/api/v1/jobs/job-100/segments/0/alternatives")) {
        return new Response(JSON.stringify(alts), { status: 200 });
      }
      if (url.endsWith("/api/v1/jobs/job-100/segments/1/upload") && init?.method === "POST") {
        return new Response(
          JSON.stringify({
            ...SAMPLE_SEGMENTS[1],
            asset_type: "user_upload",
            asset_storage_key: "uploads/job-100/seg_1_custom.mp4",
          }),
          { status: 200 }
        );
      }
      return new Response("{}", { status: 404 });
    });

    render(<TimelineEditor jobId="job-100" accessToken="tok" />);

    await waitFor(() => {
      expect(screen.getByTestId("timeline-segment-row-0")).toBeTruthy();
    });

    // Edit dialogue
    const dialogueInput = screen.getByLabelText("Dialogue for segment 1");
    fireEvent.change(dialogueInput, { target: { value: "Updated tile splitting line." } });
    fireEvent.click(screen.getByRole("button", { name: /Save/i }));

    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(
        expect.stringContaining("/api/v1/jobs/job-100/segments/0"),
        expect.objectContaining({
          method: "PATCH",
          body: JSON.stringify({ spoken_text: "Updated tile splitting line." }),
        })
      );
    });

    // Open Alternatives & one-click swap
    const row0 = screen.getByTestId("timeline-segment-row-0");
    fireEvent.click(within(row0).getByRole("button", { name: /Alternatives/i }));

    await waitFor(() => {
      expect(screen.getByText("GPU Cluster Visualization")).toBeTruthy();
    });

    fireEvent.click(screen.getByRole("button", { name: /^Swap$/i }));
    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(
        expect.stringContaining("/api/v1/jobs/job-100/segments/0"),
        expect.objectContaining({
          method: "PATCH",
          body: JSON.stringify({
            asset_type: "stock_openverse",
            asset_storage_key: "https://example.com/gpu-full.jpg",
          }),
        })
      );
    });

    // Drag-and-drop upload on segment 1
    const row1 = screen.getByTestId("timeline-segment-row-1");
    const file = new File(["video-bytes"], "custom.mp4", { type: "video/mp4" });
    fireEvent.drop(row1, { dataTransfer: { files: [file] } });

    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(
        expect.stringContaining("/api/v1/jobs/job-100/segments/1/upload"),
        expect.objectContaining({
          method: "POST",
        })
      );
    });
  });

  it("always shows compiled video when available and seeks currentTime on segment click", async () => {
    render(
      <TimelineEditor
        jobId="job-100"
        accessToken="tok"
        initialSegments={SAMPLE_SEGMENTS}
        compiledPreviewKey="jobs/job-100/rev_1/compiled_preview.mp4"
      />
    );

    const video = screen.getByTestId("timeline-compiled-video") as HTMLVideoElement;
    expect(video.getAttribute("src")).toContain("compiled_preview.mp4");

    fireEvent.click(screen.getByTestId("timeline-segment-row-1"));
    expect(video.currentTime).toBe(1.5);
  });
});
