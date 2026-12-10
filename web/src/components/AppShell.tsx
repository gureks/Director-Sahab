import { signOut } from "@/auth";
import { SidebarNav } from "@/components/SidebarNav";

interface AppShellProps {
  totalCostInr: string;
  userEmail?: string | null;
  children: React.ReactNode;
}

export function AppShell({ totalCostInr, userEmail, children }: AppShellProps) {
  async function handleSignOut() {
    "use server";
    await signOut({ redirectTo: "/login" });
  }

  return (
    <SidebarNav totalCostInr={totalCostInr} userEmail={userEmail} signOutAction={handleSignOut}>
      {children}
    </SidebarNav>
  );
}
