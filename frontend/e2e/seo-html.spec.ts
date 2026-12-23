import { expect, test } from "@playwright/test";

test.beforeEach(async ({ page }) => {
  await page.addInitScript(() => {
    window.localStorage.setItem("lang", "en");
    window.localStorage.setItem("newsletterPrompted", "1");
  });
});

test("interactive map keeps a clean layout with crawlable headings and links", async ({ page }) => {
  const consoleErrors: string[] = [];
  page.on("console", (message) => {
    if (message.type() === "error") consoleErrors.push(message.text());
  });
  page.on("pageerror", (error) => {
    consoleErrors.push(error.message);
  });

  await page.goto("/map/spain?lat=41.59&lng=1.83&z=12");
  await page.getByRole("button", { name: "I understand" }).click();
  await expect(page.locator(".leaflet-container")).toBeVisible();
  await expect(page.getByRole("heading", { level: 1 })).toHaveCount(1);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(/highline scouting map/i);

  const directory = page.getByRole("navigation", { name: "Map and collection directory" });
  await expect(directory).toBeAttached();
  await expect(directory.getByRole("link", { name: /spain/i })).toHaveAttribute("href", "/map/spain");

  await page.getByRole("button", { name: "Menu" }).click();
  await page.getByRole("combobox", { name: "Country" }).click();
  await expect(page.getByRole("option", { name: /spain/i }).locator("a")).toHaveAttribute(
    "href",
    "/map/spain",
  );

  const mapBox = await page.locator(".leaflet-container").boundingBox();
  expect(mapBox?.width ?? 0).toBeGreaterThan(300);
  expect(mapBox?.height ?? 0).toBeGreaterThan(300);
  expect(consoleErrors.filter((text) => !/favicon|geoapify/i.test(text))).toEqual([]);
});

test("how it works exposes crawlable language and map links", async ({ page }) => {
  await page.goto("/en/how-it-works");
  await expect(page.getByRole("heading", { level: 1 })).toContainText("How it works");
  await expect(page.getByRole("link", { name: "Explore the map" })).toHaveAttribute("href", "/");
  await expect(page.getByRole("link", { name: "Català" })).toHaveAttribute("href", "/ca/how-it-works");
  await expect(page.getByRole("link", { name: "Spain" })).toHaveAttribute("href", "/map/spain");
});
