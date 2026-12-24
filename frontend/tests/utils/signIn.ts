import { expect, type Page } from "@playwright/test"

type Person = { email: string; org: string; role: "admin" | "user" | "" }

/** Sign in through the stand-in provider in backend/dev/oidc.py. */
export async function submitSignIn(page: Page, person: Person) {
  await page.goto("/login")
  await page.getByRole("link", { name: "Continue with Synetix ID" }).click()
  await page.getByLabel("Email").fill(person.email)
  await page.getByLabel("Organization").fill(person.org)
  await page.getByLabel("Role").selectOption(person.role)
  await page.getByRole("button", { name: "Sign in" }).click()
}

export async function signIn(page: Page, person: Person) {
  await submitSignIn(page, person)
  await expect(page.getByText("Welcome back, nice to see you")).toBeVisible()
}
