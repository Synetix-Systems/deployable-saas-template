import { useSuspenseQuery } from "@tanstack/react-query"
import { createFileRoute, redirect } from "@tanstack/react-router"
import { ExternalLink } from "lucide-react"
import { Suspense } from "react"

import { UsersService } from "@/client"
import { columns } from "@/components/Admin/columns"
import { DataTable } from "@/components/Common/DataTable"
import PendingUsers from "@/components/Pending/PendingUsers"
import { Button } from "@/components/ui/button"
import useAuth, { currentUserQuery, managePeopleUrl } from "@/hooks/useAuth"
import { queryClient } from "@/lib/queryClient"

export const Route = createFileRoute("/_layout/admin")({
  component: Admin,
  beforeLoad: async () => {
    const user = await queryClient.ensureQueryData(currentUserQuery)
    if (user.role !== "admin") {
      throw redirect({
        to: "/",
      })
    }
  },
  head: () => ({
    meta: [
      {
        title: "People - FastAPI Template",
      },
    ],
  }),
})

function UsersTable() {
  const { user: currentUser } = useAuth()
  const { data: users } = useSuspenseQuery({
    queryKey: ["users"],
    queryFn: () => UsersService.readUsers({ skip: 0, limit: 100 }),
  })

  return (
    <DataTable
      columns={columns}
      data={users.data.map((user) => ({
        ...user,
        isCurrentUser: currentUser?.id === user.id,
      }))}
    />
  )
}

function Admin() {
  const { user } = useAuth()

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">People</h1>
          <p className="text-muted-foreground">
            People from {user?.organization.name} who have signed in to this app
          </p>
        </div>
        <Button asChild variant="outline">
          <a href={managePeopleUrl()}>
            Manage in Synetix ID
            <ExternalLink aria-hidden="true" />
          </a>
        </Button>
      </div>
      <Suspense fallback={<PendingUsers />}>
        <UsersTable />
      </Suspense>
    </div>
  )
}
