import { createFileRoute } from "@tanstack/react-router"
import { z } from "zod"

import { AuthLayout } from "@/components/Common/AuthLayout"
import { Button } from "@/components/ui/button"
import { signInUrl } from "@/hooks/useAuth"

const errors = {
  no_access:
    "Your account does not have access to this app. Ask an admin in your organization to give you access.",
  failed: "Sign-in did not finish. Try again.",
}

export const Route = createFileRoute("/login")({
  component: Login,
  validateSearch: z.object({
    error: z.enum(["no_access", "failed"]).optional().catch(undefined),
  }),
  head: () => ({
    meta: [
      {
        title: "Sign In - FastAPI Template",
      },
    ],
  }),
})

function Login() {
  const { error } = Route.useSearch()

  return (
    <AuthLayout>
      <main className="flex flex-col gap-6 text-center">
        <div className="flex flex-col gap-2">
          <h1 className="text-2xl font-semibold tracking-tight text-balance">
            Sign in to continue
          </h1>
          <p className="text-sm text-muted-foreground text-pretty">
            Use the Synetix ID account that your organization gave you.
          </p>
        </div>
        {error && (
          <p role="alert" className="text-sm text-destructive text-pretty">
            {errors[error]}
          </p>
        )}
        <Button asChild size="lg" className="motion-safe:active:scale-[0.97]">
          <a href={signInUrl()}>Continue with Synetix ID</a>
        </Button>
      </main>
    </AuthLayout>
  )
}
