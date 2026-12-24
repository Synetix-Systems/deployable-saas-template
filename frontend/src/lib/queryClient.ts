import { MutationCache, QueryCache, QueryClient } from "@tanstack/react-query"

import { ApiError } from "@/client"

const handleApiError = (error: Error) => {
  // 401 = no session. A 403 is a missing permission, so the user stays.
  if (
    error instanceof ApiError &&
    error.status === 401 &&
    window.location.pathname !== "/login"
  ) {
    window.location.assign("/login")
  }
}

export const queryClient = new QueryClient({
  queryCache: new QueryCache({ onError: handleApiError }),
  mutationCache: new MutationCache({ onError: handleApiError }),
})
