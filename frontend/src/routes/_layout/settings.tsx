import { createFileRoute } from "@tanstack/react-router"

import useAuth from "@/hooks/useAuth"

export const Route = createFileRoute("/_layout/settings")({
  component: UserSettings,
  head: () => ({
    meta: [
      {
        title: "Profile - FastAPI Template",
      },
    ],
  }),
})

function UserSettings() {
  const { user } = useAuth()

  if (!user) {
    return null
  }

  const rows = [
    ["Full name", user.full_name || "Not set"],
    ["Email", user.email],
    ["Organization", user.organization.name],
    ["Role", user.role === "admin" ? "Admin" : "User"],
  ]

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Profile</h1>
        <p className="text-muted-foreground">
          These details come from Synetix ID. Change them there.
        </p>
      </div>
      <dl className="grid max-w-md gap-4">
        {rows.map(([label, value]) => (
          <div key={label}>
            <dt className="text-sm text-muted-foreground">{label}</dt>
            <dd className="font-medium wrap-break-word">{value}</dd>
          </div>
        ))}
      </dl>
    </div>
  )
}
