import { expect, test } from "@playwright/test";

test.use({
  geolocation: { latitude: 41.98, longitude: 2.82 },
  permissions: ["geolocation"],
});

test.beforeEach(async ({ page }) => {
  await page.addInitScript(() => {
    localStorage.setItem("lang", "en");
    localStorage.setItem("country", "spain");
    localStorage.setItem("newsletterPrompted", "1");
  });
  await page.route("**/countries", (route) => route.fulfill({
    json: { countries: [
      { id: "spain", bounds_lonlat: [-9, 36, 4, 44] },
      { id: "france", bounds_lonlat: [-5, 41, 8, 51] },
    ] },
  }));
});

test("Find me centers on Girona and keeps Spain in overlapping country bounds", async ({ page }) => {
  await page.goto("/?lat=40&lng=-3&z=6");
  await page.getByRole("button", { name: "I understand" }).click();

  const request = page.waitForRequest((request) => {
    const url = new URL(request.url());
    const bbox = url.searchParams.get("bbox_lonlat")?.split(",").map(Number);
    return url.pathname === "/zones" && url.searchParams.get("country") === "spain"
      && !!bbox && Math.abs((bbox[0] + bbox[2]) / 2 - 2.82) < 0.01
      && Math.abs((bbox[1] + bbox[3]) / 2 - 41.98) < 0.01;
  });
  await page.getByRole("button", { name: "Find me", exact: true }).click();
  await request;
});

test("Find me shows one location dot that moves on the next fix", async ({ context, page }) => {
  await page.goto("/?lat=46&lng=5&z=13");
  await page.getByRole("button", { name: "I understand" }).click();

  const dot = page.getByRole("img", { name: "Your location" });
  const findMe = page.getByRole("button", { name: "Find me", exact: true });
  await expect(dot).toHaveCount(0);
  await findMe.click();
  await expect(dot).toBeVisible();

  await context.setGeolocation({ latitude: 46, longitude: 5.02 });
  await Promise.all([
    page.waitForRequest((request) => {
      const url = new URL(request.url());
      const bbox = url.searchParams.get("bbox_lonlat")?.split(",").map(Number);
      return url.pathname === "/zones" && !!bbox
        && Math.abs((bbox[0] + bbox[2]) / 2 - 5.02) < 0.001;
    }),
    findMe.click(),
  ]);
  await expect(dot).toHaveCount(1);

  const map = page.locator(".leaflet-container");
  await expect.poll(async () => {
    const bounds = await map.boundingBox();
    const marker = await dot.boundingBox();
    if (!bounds || !marker) return Infinity;
    return Math.abs(marker.x + marker.width / 2 - (bounds.x + bounds.width / 2));
  }).toBeLessThan(3);
});

test("Find me centers outside coverage and keeps the selected country", async ({ context, page }) => {
  await context.setGeolocation({ latitude: 0, longitude: 0 });
  await page.goto("/?lat=40&lng=-3&z=6");
  await page.getByRole("button", { name: "I understand" }).click();

  const [request] = await Promise.all([
    page.waitForRequest((request) => new URL(request.url()).pathname === "/zones"),
    page.getByRole("button", { name: "Find me", exact: true }).click(),
  ]);
  const params = new URL(request.url()).searchParams;
  const [west, south, east, north] = params.get("bbox_lonlat")!.split(",").map(Number);
  expect((west + east) / 2).toBeCloseTo(0);
  expect((south + north) / 2).toBeCloseTo(0);
  expect(params.get("country")).toBe("spain");
  await expect(page.getByRole("img", { name: "Your location" })).toBeVisible();
});

test("Find me reports a denied location permission", async ({ page }) => {
  await page.addInitScript(() => {
    navigator.geolocation.getCurrentPosition = (_success, error) => {
      error?.({ code: 1 } as GeolocationPositionError);
    };
  });
  await page.goto("/?lat=40&lng=-3&z=6");
  await page.getByRole("button", { name: "I understand" }).click();

  const findMe = page.getByRole("button", { name: "Find me", exact: true });
  await findMe.click();

  await expect(page.getByRole("alert")).toContainText("Location permission was denied");
  await expect(page).toHaveURL(/\?lat=40&lng=-3&z=6$/);
  await expect(findMe).toBeEnabled();
});
