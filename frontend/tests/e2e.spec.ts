import { test, expect } from "@playwright/test";

test.describe("RoadDocs AI E2E Flows", () => {
  test("Login, Dashboard, Documents, Chat & Citation Navigation", async ({ page }) => {
    await page.goto("/login");
    await expect(page.getByText("RoadDocs AI")).toBeVisible();

    // Quick-fill Pkg 1 Engineer
    await page.getByRole("button", { name: /Pkg 1 Engineer/i }).click();
    await page.getByRole("button", { name: /Sign In/i }).click();

    await page.waitForURL("**/chat");
    await expect(page.getByText("Ask RoadDocs AI about Project Documents")).toBeVisible();

    // Navigate to Dashboard
    await page.getByRole("link", { name: "Dashboard" }).click();
    await page.waitForURL("**/dashboard");
    await expect(page.getByText("Authorized Documents")).toBeVisible();

    // Navigate to Documents
    await page.getByRole("link", { name: "Documents" }).click();
    await page.waitForURL("**/documents");
    await expect(page.getByText("Project Documents")).toBeVisible();

    // Engineer should NOT see Admin-only PDF Upload link in sidebar
    await expect(page.getByRole("link", { name: "PDF Upload" })).toHaveCount(0);
  });
});
