import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { SidebarNav } from "@/components/SidebarNav";
import { PipelineClient } from "@/components/pipeline/PipelineClient";
import { AssetActions } from "@/components/pipeline/AssetActions";
import type { PipelineJob } from "@/components/pipeline/types";

vi.mock("next/navigation", () => ({
  usePathname: () => "/pipeline",
}));

const SAMPLE_JOBS: PipelineJob[] = [
  {
    id: "job-1",
    creator_handle: "@gurek.work",
    topic_title: "Why Local LLMs Beat Cloud APIs in 2026",
    stage: "SCRIPT_REVIEW",
    active_revision: 2,
    cost_inr: 14.5,
    script_revisions: [
      {
        revision_number: 2,
        hooks: [{ display_text: "Stop paying per token for simple workflows." }],
      },
    ],
    artifacts: {
      final_video_key: "renders/job-1/final.mp4",
    },
  },
  {
    id: "job-2",
    creator_handle: "@ai.daily",
    topic_title: "Zero-Dollar Storyboard Gate Explained",
    stage: "STORYBOARD_VISUALS",
    active_revision: 1,
    cost_inr: 4.25,
  },
];

describe("SidebarNav Gate Dashboard", () => {
  afterEach(() => {
    cleanup();
  });

  it("enables Gate Dashboard link and hover submenus for /pipeline", () => {
    render(
      <SidebarNav totalCostInr="18.75" userEmail="admin@directorsahab.dev" signOutAction={async () => {}}>
        <div>Content</div>
      </SidebarNav>
    );

    const gateLink = screen.getByRole("link", { name: /Gate Dashboard/i });
    expect(gateLink.getAttribute("href")).toBe("/pipeline");

    fireEvent.mouseEnter(gateLink.closest("li")!);
    expect(screen.getByRole("link", { name: "Kanban Board" }).getAttribute("href")).toBe(
      "/pipeline?view=kanban"
    );
    expect(screen.getByRole("link", { name: "Tabular View" }).getAttribute("href")).toBe(
      "/pipeline?view=table"
    );
    expect(screen.getByRole("link", { name: "Swipe Triage" }).getAttribute("href")).toBe(
      "/pipeline?view=swipe"
    );
  });
});

describe("PipelineClient & Views", () => {
  const fetchMock = vi.fn();

  beforeEach(() => {
    fetchMock.mockReset();
    fetchMock.mockImplementation(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/api/v1/pipeline/jobs")) {
        return new Response(JSON.stringify(SAMPLE_JOBS), { status: 200 });
      }
      return new Response(JSON.stringify({ ok: true }), { status: 200 });
    });
    vi.stubGlobal("fetch", fetchMock);
  });

  afterEach(() => {
    cleanup();
    vi.unstubAllGlobals();
  });

  it("renders all 7 Kanban columns and card metadata", () => {
    render(<PipelineClient initialJobs={SAMPLE_JOBS} initialView="kanban" accessToken="tok" />);

    expect(screen.getByText("Idea Inbox")).toBeTruthy();
    expect(screen.getByText("Script & Hook Review")).toBeTruthy();
    expect(screen.getByText("Voice Audition")).toBeTruthy();
    expect(screen.getByText("Storyboard & Visuals")).toBeTruthy();
    expect(screen.getByText("Avatar Rendering")).toBeTruthy();
    expect(screen.getByText("Ready to Publish")).toBeTruthy();
    expect(screen.getByText("Published & Live")).toBeTruthy();

    expect(screen.getAllByText("@gurek.work").length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText("Rev 2")).toBeTruthy();
    expect(screen.getByText("₹14.50")).toBeTruthy();

    const jobLink = screen.getByRole("link", {
      name: "Why Local LLMs Beat Cloud APIs in 2026",
    });
    expect(jobLink.getAttribute("href")).toBe("/jobs/job-1");
  });

  it("triggers Approve (with explicit_approval on Paid Gate) and Rollback from Kanban", async () => {
    render(<PipelineClient initialJobs={SAMPLE_JOBS} initialView="kanban" accessToken="tok" />);

    fireEvent.click(screen.getByRole("button", { name: /Approve Zero-Dollar Storyboard Gate Explained/i }));

    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(
        expect.stringContaining("/api/v1/pipeline/jobs/job-2/transition"),
        expect.objectContaining({
          method: "POST",
          body: JSON.stringify({ action: "approve", explicit_approval: true }),
        })
      );
    });

    fireEvent.click(screen.getByRole("button", { name: /Rollback Why Local LLMs Beat Cloud APIs in 2026/i }));

    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(
        expect.stringContaining("/api/v1/pipeline/jobs/job-1/rollback"),
        expect.objectContaining({
          method: "POST",
          body: JSON.stringify({ revision_number: 1 }),
        })
      );
    });
  });

  it("switches to Tabular View, filters, and runs Bulk Transition", async () => {
    render(<PipelineClient initialJobs={SAMPLE_JOBS} initialView="kanban" accessToken="tok" />);

    fireEvent.click(screen.getByRole("tab", { name: /Tabular View/i }));
    expect(screen.getByTestId("tabular-view")).toBeTruthy();

    fireEvent.change(screen.getByLabelText("Filter by creator"), {
      target: { value: "@ai.daily" },
    });
    expect(screen.queryByText("Why Local LLMs Beat Cloud APIs in 2026")).toBeNull();
    expect(screen.getByText("Zero-Dollar Storyboard Gate Explained")).toBeTruthy();

    fireEvent.click(screen.getByLabelText("Select Zero-Dollar Storyboard Gate Explained"));
    fireEvent.click(screen.getByRole("button", { name: /Approve Selected/i }));

    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(
        expect.stringContaining("/api/v1/pipeline/jobs/bulk-transition"),
        expect.objectContaining({
          method: "POST",
          body: JSON.stringify({ job_ids: ["job-2"], action: "approve" }),
        })
      );
    });
  });

  it("supports 4-way Swipe Deck actions (Defer, Reject with chips, Revise, Approve)", async () => {
    render(<PipelineClient initialJobs={SAMPLE_JOBS} initialView="swipe" accessToken="tok" />);
    expect(screen.getByTestId("swipe-deck")).toBeTruthy();
    expect(screen.getByText("Why Local LLMs Beat Cloud APIs in 2026")).toBeTruthy();

    // Defer moves job-1 to end of queue, bringing job-2 to top
    fireEvent.click(screen.getByRole("button", { name: /Defer/i }));
    await waitFor(() => {
      expect(screen.getByText("Zero-Dollar Storyboard Gate Explained")).toBeTruthy();
    });

    // Revise opens feedback box and submits to /api/v1/jobs/{id}/feedback
    fireEvent.click(screen.getByRole("button", { name: /Revise/i }));
    fireEvent.change(screen.getByLabelText("Instructional feedback"), {
      target: { value: "Tighten the opening hook" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Send Feedback" }));

    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(
        expect.stringContaining("/api/v1/jobs/job-2/feedback"),
        expect.objectContaining({
          method: "POST",
          body: JSON.stringify({
            swipe_direction: "up",
            raw_feedback: "Tighten the opening hook",
          }),
        })
      );
    });

    // Reject opens drawer with 1-tap chips and submits reject transition
    fireEvent.click(screen.getByRole("button", { name: /Reject/i }));
    fireEvent.click(screen.getByRole("button", { name: "Weak hook" }));
    fireEvent.click(screen.getByRole("button", { name: "Confirm Reject" }));

    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(
        expect.stringContaining("/api/v1/pipeline/jobs/job-2/transition"),
        expect.objectContaining({
          method: "POST",
          body: JSON.stringify({
            action: "reject",
            reason_or_note: "Weak hook",
          }),
        })
      );
    });
  });
});

describe("AssetActions", () => {
  afterEach(() => {
    cleanup();
    vi.unstubAllGlobals();
  });

  it("renders Direct Download URL and triggers navigator.share when supported", async () => {
    const shareMock = vi.fn().mockResolvedValue(undefined);
    const canShareMock = vi.fn().mockReturnValue(true);
    vi.stubGlobal("navigator", {
      share: shareMock,
      canShare: canShareMock,
    });
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(new Response(new Blob(["video"], { type: "video/mp4" }), { status: 200 }))
    );

    const onNotify = vi.fn();
    render(<AssetActions assetKey="renders/job-1/final.mp4" title="Test Video" onNotify={onNotify} />);

    const downloadLink = screen.getByRole("link", { name: /Direct Download final.mp4/i });
    expect(downloadLink.getAttribute("href")).toContain(
      "/api/v1/pipeline/assets/renders/job-1/final.mp4/download"
    );

    fireEvent.click(screen.getByRole("button", { name: /Native Share final.mp4/i }));

    await waitFor(() => {
      expect(shareMock).toHaveBeenCalledTimes(1);
      expect(onNotify).toHaveBeenCalledWith("Shared asset via native share sheet");
    });
  });

  it("falls back gracefully when navigator.share is unavailable", async () => {
    const writeTextMock = vi.fn().mockResolvedValue(undefined);
    vi.stubGlobal("navigator", {
      clipboard: { writeText: writeTextMock },
    });

    const onNotify = vi.fn();
    render(<AssetActions assetKey="renders/job-1/final.mp4" onNotify={onNotify} />);

    fireEvent.click(screen.getByRole("button", { name: /Native Share final.mp4/i }));

    await waitFor(() => {
      expect(writeTextMock).toHaveBeenCalledWith(
        expect.stringContaining("/api/v1/pipeline/assets/renders/job-1/final.mp4/download")
      );
      expect(onNotify).toHaveBeenCalledWith("Native share unavailable — download link copied");
    });
  });
});
