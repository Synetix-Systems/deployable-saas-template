import { expect, test } from "@playwright/test"

test("An admin sees people and a link to manage them", async ({ page }) => {
  await page.goto("/admin")
  await expect(page.getByRole("heading", { name: "People" })).toBeVisible()
  await expect(
    page.getByRole("cell", { name: "ada@example.com" }),
  ).toBeVisible()
  await expect(
    page.getByRole("link", { name: "Manage in Synetix ID" }),
  ).toBeVisible()
})

test("The profile shows the organization and the role", async ({ page }) => {
  await page.goto("/settings")
  await expect(page.getByRole("definition")).toHaveText([
    "Ada Admin",
    "ada@example.com",
    "Acme",
    "Admin",
  ])
})
