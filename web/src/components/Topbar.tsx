import Link from "next/link";
import { Clapperboard, Coins, LogOut, Users } from "lucide-react";
import { signOut } from "@/auth";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";

interface TopbarProps {
  totalCostInr: string;
  userEmail?: string | null;
}

export function Topbar({ totalCostInr, userEmail }: TopbarProps) {
  return (
    <header className="sticky top-0 z-30 border-b border-border bg-background/80 backdrop-blur">
      <div className="mx-auto flex h-14 max-w-6xl items-center justify-between px-4">
        <div className="flex items-center gap-6">
          <Link href="/" className="flex items-center gap-2 font-semibold tracking-tight">
            <Clapperboard className="h-5 w-5 text-primary" />
            <span>Director Sahab</span>
          </Link>
          <nav className="flex items-center gap-4 text-sm text-muted-foreground">
            <Link href="/creators" className="flex items-center gap-1.5 hover:text-foreground">
              <Users className="h-4 w-4" />
              <span>Creators</span>
            </Link>
            <Link href="/ledger" className="flex items-center gap-1.5 hover:text-foreground">
              <Coins className="h-4 w-4" />
              <span>Token Ledger</span>
            </Link>
          </nav>
        </div>

        <div className="flex items-center gap-3">
          <Link href="/ledger">
            <Badge variant="secondary" className="gap-1 px-3 py-1 font-mono text-xs">
              <span>₹{Number(totalCostInr || 0).toFixed(2)}</span>
            </Badge>
          </Link>
          {userEmail && <span className="hidden text-xs text-muted-foreground sm:inline">{userEmail}</span>}
          <form
            action={async () => {
              "use server";
              await signOut({ redirectTo: "/login" });
            }}
          >
            <Button variant="ghost" size="sm" type="submit" title="Sign out">
              <LogOut className="h-4 w-4" />
            </Button>
          </form>
        </div>
      </div>
    </header>
  );
}
