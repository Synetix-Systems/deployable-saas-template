import { test as setup } from "@playwright/test"
import { signIn } from "./utils/signIn"

setup("authenticate", async ({ page }) => {
  await signIn(page, { email: "ada@example.com", org: "Acme", role: "admin" })
  await page.context().storageState({ path: "playwright/.auth/user.json" })
})
