import NextAuth from "next-auth";
import Credentials from "next-auth/providers/credentials";
import { authConfig } from "./auth.config";

const API_INTERNAL_URL = process.env.API_INTERNAL_URL || "http://localhost:8000";

export const { handlers, auth, signIn, signOut } = NextAuth({
  ...authConfig,
  providers: [
    Credentials({
      name: "Credentials",
      credentials: {
        email: { label: "Email", type: "email" },
        password: { label: "Password", type: "password" },
      },
      async authorize(credentials) {
        if (!credentials?.email || !credentials?.password) {
          return null;
        }

        const resp = await fetch(`${API_INTERNAL_URL}/api/v1/auth/login`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            email: credentials.email,
            password: credentials.password,
          }),
        });

        if (!resp.ok) {
          return null;
        }

        const data = await resp.json();
        return {
          id: data.user_id,
          email: data.email,
          name: data.full_name,
          role: data.role,
          workspaceId: data.workspace_id,
          accessToken: data.access_token,
        };
      },
    }),
  ],
});
