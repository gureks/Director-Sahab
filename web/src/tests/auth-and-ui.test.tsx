import { describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import { authConfig } from "@/auth.config";
import { CreatorStudioClient } from "@/components/CreatorStudioClient";
import { SidebarNav } from "@/components/SidebarNav";

vi.mock("next/navigation", () => ({
  usePathname: () => "/creators",
}));

describe("authConfig route protection", () => {
  it("blocks unauthenticated users on protected routes", () => {
    const allowed = authConfig.callbacks.authorized({
      auth: null,
      request: { nextUrl: new URL("http://localhost:3000/creators") } as never,
    });
    expect(allowed).toBe(false);
  });

  it("allows unauthenticated users on /login", () => {
    const allowed = authConfig.callbacks.authorized({
      auth: null,
      request: { nextUrl: new URL("http://localhost:3000/login") } as never,
    });
    expect(allowed).toBe(true);
  });

  it("redirects authenticated users away from /login", () => {
    const res = authConfig.callbacks.authorized({
      auth: { user: { email: "admin@directorsahab.dev" } } as never,
      request: { nextUrl: new URL("http://localhost:3000/login") } as never,
    });
    expect(res).toBeInstanceOf(Response);
  });
});

describe("CreatorStudioClient", () => {
  it("renders 4 looks recommended badge when creator has fewer than 4 looks", () => {
    render(
      <CreatorStudioClient
        accessToken="test-token"
        initialCreators={[
          {
            id: "1",
            handle: "@gurek.work",
            display_name: "Gurek",
            brand_voice_prompt: "Pragmatic AI engineer",
            phonetic_dictionary: {},
            default_speech_rate: "1.15",
            voicestudio_voice_id: "v1",
            heygen_look_pool: ["look_1"],
            platform_cta_configs: {},
          },
        ]}
      />
    );
    expect(screen.getByText("@gurek.work")).toBeTruthy();
    expect(screen.getByText("4 looks recommended")).toBeTruthy();
  });
});

describe("SidebarNav", () => {
  it("renders categorized nav and shows subpages submenu on hover", () => {
    render(
      <SidebarNav totalCostInr="12.34" userEmail="admin@directorsahab.dev" signOutAction={async () => {}}>
        <div>Content</div>
      </SidebarNav>
    );
    expect(screen.getByText("Workspace")).toBeTruthy();
    expect(screen.getByText("Avatars & Feeds")).toBeTruthy();
    expect(screen.getByText("Creator Analysis")).toBeTruthy();
    expect(screen.getByText("Observability")).toBeTruthy();

    const creatorLink = screen.getByText("Avatar Studio").closest("li")!;
    fireEvent.mouseEnter(creatorLink);
    expect(screen.getByText("All Avatars")).toBeTruthy();
    expect(screen.getByText("New Avatar")).toBeTruthy();
  });
});
