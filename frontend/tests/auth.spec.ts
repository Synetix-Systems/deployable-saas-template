import { expect, test } from "@playwright/test"
import { randomEmail } from "./utils/random"
import { signIn, submitSignIn } from "./utils/signIn"

test.use({ storageState: { cookies: [], origins: [] } })

test("A visitor without a session goes to the sign-in page", async ({
  page,
}) => {
  await page.goto("/items")
  await expect(page).toHaveURL("/login")
})

test("Sign in, stay signed in, and sign out", async ({ page }) => {
  await signIn(page, { email: randomEmail(), org: "Acme", role: "user" })
  await page.reload()
  await expect(page.getByText("Welcome back, nice to see you")).toBeVisible()
  await expect(page.getByRole("link", { name: "People" })).toBeHidden()

  await page.getByTestId("user-menu").click()
  await page.getByRole("menuitem", { name: "Sign Out" }).click()
  await expect(page).toHaveURL("/login")
  await page.goto("/items")
  await expect(page).toHaveURL("/login")
})

test("A person without a role sees why", async ({ page }) => {
  await submitSignIn(page, { email: randomEmail(), org: "Acme", role: "" })
  await expect(page.getByRole("alert")).toContainText("does not have access")
})

test("JavaScript cannot read the session", async ({ page }) => {
  await signIn(page, { email: randomEmail(), org: "Acme", role: "user" })
  expect(await page.evaluate(() => document.cookie)).not.toContain("session")
  expect(await page.evaluate(() => localStorage.getItem("access_token"))).toBe(
    null,
  )
})

test("A user cannot open the people page", async ({ page }) => {
  await signIn(page, { email: randomEmail(), org: "Acme", role: "user" })
  await page.goto("/admin")
  await expect(page).toHaveURL("/")
})
