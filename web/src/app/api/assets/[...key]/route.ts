import { auth } from "@/auth";

export async function GET(
  _req: Request,
  { params }: { params: Promise<{ key: string[] }> }
) {
  const session = await auth();
  const accessToken = (session as { accessToken?: string } | null)?.accessToken;
  if (!accessToken) {
    return new Response("Unauthorized", { status: 401 });
  }

  const { key } = await params;
  const storageKey = key.join("/");
  const apiInternalUrl = process.env.API_INTERNAL_URL || "http://localhost:8000";

  const upstream = await fetch(
    `${apiInternalUrl}/api/v1/pipeline/assets/${encodeURIComponent(storageKey).replace(/%2F/g, "/")}/download`,
    {
      headers: { Authorization: `Bearer ${accessToken}` },
      cache: "no-store",
    }
  );

  if (!upstream.ok || !upstream.body) {
    return new Response("Asset unavailable", { status: upstream.status });
  }

  return new Response(upstream.body, {
    headers: {
      "Content-Type": upstream.headers.get("Content-Type") || "audio/wav",
      "Content-Disposition": upstream.headers.get("Content-Disposition") || "inline",
    },
  });
}
