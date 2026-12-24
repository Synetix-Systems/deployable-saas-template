import { queryOptions, useQuery } from "@tanstack/react-query"

import { AuthService, OpenAPI, UsersService } from "@/client"
import { handleError } from "@/utils"
import useCustomToast from "./useCustomToast"

export const currentUserQuery = queryOptions({
  queryKey: ["currentUser"],
  queryFn: () => UsersService.readUserMe(),
  retry: false,
  staleTime: 60_000,
})

// Full page navigations: the API redirects the browser to Synetix ID.
export const signInUrl = () => `${OpenAPI.BASE}/api/v1/auth/login`
export const managePeopleUrl = () => `${OpenAPI.BASE}/api/v1/auth/manage`

const useAuth = () => {
  const { showErrorToast } = useCustomToast()
  const { data: user } = useQuery(currentUserQuery)

  const logout = async () => {
    try {
      const { url } = await AuthService.logout()
      window.location.assign(url)
    } catch (error) {
      handleError.call(showErrorToast, error as never)
    }
  }

  return { logout, user }
}

export default useAuth
