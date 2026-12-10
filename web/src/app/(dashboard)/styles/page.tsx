import { auth } from "@/auth";
import { AppShell } from "@/components/AppShell";
import {
  StyleLabClient,
  type StyleLabJob,
  type StyleLabTab,
  type StyleSkill,
} from "@/components/timeline/StyleLabClient";
import { apiFetch } from "@/lib/api";

function parseTab(raw?: string): StyleLabTab {
  if (raw === "import" || raw === "extract" || raw === "stack" || raw === "library") {
    return raw;
  }
  return "library";
}

export default async function StylesPage({
  searchParams,
}: {
  searchParams: Promise<{ tab?: string }>;
}) {
  const session = await auth();
  const accessToken = (session as { accessToken?: string } | null)?.accessToken || "";
  const params = await searchParams;
  const initialTab = parseTab(params.tab);

  let styles: StyleSkill[] = [];
  let jobs: StyleLabJob[] = [];
  let totalCostInr = "0";

  if (accessToken) {
    try {
      const [fetchedStyles, fetchedJobs, summary] = await Promise.all([
        apiFetch<StyleSkill[]>("/api/v1/styles", accessToken),
        apiFetch<StyleLabJob[]>("/api/v1/pipeline/jobs", accessToken),
        apiFetch<{ total_cost_inr: string }>("/api/v1/ledger/summary", accessToken),
      ]);
      styles = fetchedStyles;
      jobs = fetchedJobs;
      totalCostInr = summary.total_cost_inr;
    } catch {
      // Graceful fallback when API is unreachable during SSR/build
    }
  }

  return (
    <AppShell totalCostInr={totalCostInr} userEmail={session?.user?.email}>
      <StyleLabClient
        initialStyles={styles}
        initialJobs={jobs}
        initialTab={initialTab}
        accessToken={accessToken}
      />
    </AppShell>
  );
}
