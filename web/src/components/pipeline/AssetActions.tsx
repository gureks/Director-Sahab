"use client";

import { useState } from "react";
import { Download, Share2 } from "lucide-react";
import { getApiBaseUrl } from "@/lib/api";
import { Button } from "@/components/ui/button";

interface AssetActionsProps {
  assetKey: string;
  title?: string;
  accessToken?: string;
  onNotify?: (message: string) => void;
  compact?: boolean;
}

export function buildAssetDownloadUrl(assetKey: string): string {
  const cleanKey = assetKey.replace(/^\/+/, "");
  return `${getApiBaseUrl()}/api/v1/pipeline/assets/${cleanKey}/download`;
}

export function AssetActions({
  assetKey,
  title = "Director Sahab Asset",
  accessToken,
  onNotify,
  compact = false,
}: AssetActionsProps) {
  const [sharing, setSharing] = useState(false);
  const downloadUrl = buildAssetDownloadUrl(assetKey);
  const filename = assetKey.split("/").pop() || "asset.mp4";

  const handleNativeShare = async () => {
    setSharing(true);
    try {
      if (typeof navigator !== "undefined" && typeof navigator.share === "function") {
        const headers: Record<string, string> = {};
        if (accessToken) {
          headers.Authorization = `Bearer ${accessToken}`;
        }
        const res = await fetch(downloadUrl, { headers });
        if (res.ok) {
          const blob = await res.blob();
          const file = new File([blob], filename, { type: blob.type || "video/mp4" });
          const canShareFiles =
            typeof navigator.canShare === "function" ? navigator.canShare({ files: [file] }) : true;
          if (canShareFiles) {
            await navigator.share({
              title,
              files: [file],
            });
            onNotify?.("Shared asset via native share sheet");
            return;
          }
        }
      }

      if (typeof navigator !== "undefined" && navigator.clipboard?.writeText) {
        await navigator.clipboard.writeText(downloadUrl);
        onNotify?.("Native share unavailable — download link copied");
      } else {
        onNotify?.("Native share unavailable — use Direct Download");
      }
    } catch (err) {
      if (err instanceof Error && err.name === "AbortError") {
        return;
      }
      onNotify?.("Could not open share sheet — use Direct Download");
    } finally {
      setSharing(false);
    }
  };

  return (
    <div className="flex items-center gap-1.5">
      <a
        href={downloadUrl}
        download={filename}
        aria-label={`Direct Download ${filename}`}
        className="inline-flex h-7 items-center gap-1 rounded-md border border-border bg-background px-2 text-xs font-medium text-foreground transition-colors hover:bg-muted"
      >
        <Download className="h-3.5 w-3.5" />
        {!compact && <span>Download</span>}
      </a>
      <Button
        type="button"
        variant="outline"
        size="sm"
        disabled={sharing}
        onClick={handleNativeShare}
        aria-label={`Native Share ${filename}`}
        className="h-7 gap-1 px-2 text-xs"
      >
        <Share2 className="h-3.5 w-3.5" />
        {!compact && <span>{sharing ? "Sharing..." : "Share"}</span>}
      </Button>
    </div>
  );
}
