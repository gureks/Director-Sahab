import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { ConnectorsClient } from "@/components/ConnectorsClient";
import { OutliersClient } from "@/components/OutliersClient";
import { JobDetailClient, type JobDetailData } from "@/components/JobDetailClient";

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn(), refresh: vi.fn() }),
  usePathname: () => "/jobs/job-1",
}));

describe("ConnectorsClient & OutliersClient date sorting", () => {
  afterEach(() => {
    cleanup();
  });

  it("sorts Trend Connectors table by published_at and created_at", () => {
    render(
      <ConnectorsClient
        accessToken="tok"
        initialConnectors={[]}
        initialDashboard={{
          total_scraped: 2,
          shortlisted_count: 2,
          dropped_count: 0,
          promoted_count: 0,
          avg_score: 85,
          items: [
            {
              id: "item-old",
              connector_id: "c1",
              connector_name: "HN",
              title: "Older Signal",
              url: "https://example.com/old",
              published_at: "2026-01-01T00:00:00Z",
              summary: "Old",
              score: 95,
              status: "shortlisted",
              drop_reason: null,
              metrics: { engagement: 100 },
              created_at: "2026-01-02T00:00:00Z",
            },
            {
              id: "item-new",
              connector_id: "c1",
              connector_name: "HN",
              title: "Newer Signal",
              url: "https://example.com/new",
              published_at: "2026-02-01T00:00:00Z",
              summary: "New",
              score: 80,
              status: "shortlisted",
              drop_reason: null,
              metrics: { engagement: 50 },
              created_at: "2026-02-02T00:00:00Z",
            },
          ],
        }}
      />
    );

    // Click Published header -> sorts descending (Newer Signal first)
    fireEvent.click(screen.getByText("Published"));
    const rowsAfterPub = screen.getAllByRole("row");
    expect(rowsAfterPub[1].textContent).toContain("Newer Signal");

    // Click Created header -> sorts descending (Newer Signal first), click again -> ascending (Older Signal first)
    fireEvent.click(screen.getByText("Created"));
    fireEvent.click(screen.getByText("Created"));
    const rowsAfterCreatedAsc = screen.getAllByRole("row");
    expect(rowsAfterCreatedAsc[1].textContent).toContain("Older Signal");
  });

  it("sorts Creator Analysis creators by created_at and shorts by published_at", () => {
    render(
      <OutliersClient
        accessToken="tok"
        initialAnalyses={[
          {
            id: "run-1",
            creator_profile_url: "https://youtube.com/@alpha/shorts",
            creator_handle: "@alpha",
            sample_size: 2,
            median_views: 1000,
            threshold_views: 3000,
            shortlisted_count: 1,
            dropped_count: 1,
            created_at: "2026-01-01T00:00:00Z",
            videos: [
              {
                video_id: "v1",
                title: "Older Short",
                url: "https://youtube.com/shorts/v1",
                views: 5000,
                multiplier: 5,
                duration_sec: 30,
                published_at: "2026-01-01T00:00:00Z",
                status: "shortlisted",
                drop_reason: null,
                hook_formula: "Direct",
                summary: "Old short",
              },
              {
                video_id: "v2",
                title: "Newer Short",
                url: "https://youtube.com/shorts/v2",
                views: 1200,
                multiplier: 1.2,
                duration_sec: 30,
                published_at: "2026-02-01T00:00:00Z",
                status: "dropped",
                drop_reason: "Below 3x",
                hook_formula: "Direct",
                summary: "New short",
              },
            ],
          },
          {
            id: "run-2",
            creator_profile_url: "https://youtube.com/@beta/shorts",
            creator_handle: "@beta",
            sample_size: 1,
            median_views: 500,
            threshold_views: 1500,
            shortlisted_count: 0,
            dropped_count: 1,
            created_at: "2026-02-01T00:00:00Z",
            videos: [],
          },
        ]}
      />
    );

    // Toggle Created Date sort on Grouped View
    fireEvent.click(screen.getByRole("button", { name: /Created Date/i }));
    expect(screen.getByText(/Created Date \(Oldest\)/i)).toBeTruthy();

    // Open @alpha and sort videos by Published
    fireEvent.click(screen.getByText("@alpha"));
    fireEvent.click(screen.getByText("Published"));
    const rows = screen.getAllByRole("row");
    expect(rows[1].textContent).toContain("Newer Short");
  });
});

describe("JobDetailClient 3-column UX overhaul", () => {
  const fetchMock = vi.fn();

  beforeEach(() => {
    fetchMock.mockReset();
    fetchMock.mockImplementation(async () => new Response("[]", { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);
  });

  afterEach(() => {
    cleanup();
    vi.unstubAllGlobals();
  });

  it("renders 3-column layout, always shows Voice Audition Audio when audio exists, and hides phonetic text", async () => {
    const detail: JobDetailData = {
      job: {
        id: "job-1",
        creator_handle: "@gurek.work",
        topic_title: "Fine-Tuning 8B LLM on 4GB GPU",
        stage: "STORYBOARD_VISUALS",
        active_revision: 1,
        selected_hook_index: 1,
        speech_rate_override: 1.25,
        artifacts: {
          audio_status: "ready",
          master_audio_key: "audio/job-1/body.wav",
          hooks_audio: ["audio/job-1/hook_1.wav"],
          compiled_preview_key: "jobs/job-1/rev_1/compiled_preview.mp4",
          task_logs: [
            {
              step: "Audio Synthesis",
              status: "done",
              detail: "Synthesized 1 hook + body",
              timestamp: "2026-12-10T12:00:00Z",
            },
          ],
        },
        ordered_style_skill_ids: [],
      },
      topic_seed: {
        id: "seed-1",
        source_type: "github_trending",
        source_url: "https://github.com/alpamys/soup",
        title: "Soup",
        extracted_facts: { facts: ["Runs on 3.32GB VRAM"] },
        delta_proof: {
          delta_48h_metric: "+1,240 stars in 48h",
          fact_check_verdict: "verified",
          verification_notes: "Confirmed benchmark",
          grounding_sources: [{ title: "GitHub Repo", uri: "https://github.com/alpamys/soup" }],
        },
      },
      revisions: [
        {
          id: "rev-1",
          revision_number: 1,
          hooks: [
            {
              display_text: "Stop buying cloud GPUs for 8B models.",
              phonetic_text: "SECRET_PHONETIC_HOOK_TEXT",
              hook_framework: "Contrarian",
              attention_score: 92,
              audio_key: "audio/job-1/hook_1.wav",
              approved: true,
            },
          ],
          body_display_text: "Here is how layer streaming works.",
          body_phonetic_text: "SECRET_PHONETIC_BODY_TEXT",
        },
      ],
      feedback_events: [],
    };

    render(<JobDetailClient initialDetail={detail} accessToken="tok" />);

    await waitFor(() => {
      expect(screen.getByText("Idea & Research Hub")).toBeTruthy();
    });

    expect(screen.getByText("Avatar & Script Settings")).toBeTruthy();
    expect(screen.getByText("Per-Job Multi-Style Stacker")).toBeTruthy();
    expect(screen.getByText("Compiled Video & Avatar Render")).toBeTruthy();
    expect(screen.getByText("Voice Audition Audio")).toBeTruthy();
    expect(screen.getByText("Master / Body Audio")).toBeTruthy();
    expect(screen.getByText("Activity & Task Substeps")).toBeTruthy();
    expect(screen.getByText("Instructional Feedback Compiler")).toBeTruthy();
    const timelineLinks = screen.getAllByRole("link", { name: /Open Full Timeline Editor/i });
    expect(timelineLinks.length).toBeGreaterThanOrEqual(1);
    expect(timelineLinks[0].getAttribute("href")).toBe("/jobs/job-1/timeline");

    // Verify Script & Hooks is visible and phonetic text is hidden
    expect(screen.getByText("Stop buying cloud GPUs for 8B models.")).toBeTruthy();
    expect(screen.queryByText("SECRET_PHONETIC_HOOK_TEXT")).toBeNull();
    expect(screen.queryByText("SECRET_PHONETIC_BODY_TEXT")).toBeNull();
  });
});
