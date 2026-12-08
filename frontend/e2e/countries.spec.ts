import { expect, test, type Page, type Response } from "@playwright/test";
import type { CountriesResponse, DensityFeatureCollection, ZoneFeatureCollection } from "../src/types/highliner";

type MapData = DensityFeatureCollection | ZoneFeatureCollection;

function mapResponse(page: Page, country: string, centerLongitude?: number): Promise<Response> {
  return page.waitForResponse(async (response) => {
    const url = new URL(response.url());
    const bbox = url.searchParams.get("bbox_lonlat")?.split(",").map(Number);
    const centered = centerLongitude === undefined || (bbox !== undefined
      && Math.abs((bbox[0] + bbox[2]) / 2 - centerLongitude) < (bbox[2] - bbox[0]) * 0.005);
    if (!["/density", "/zones"].includes(url.pathname)
      || url.searchParams.get("country") !== country || !centered) return false;
    // fitBounds and invalidateSize may cancel a request after its headers arrive.
    // Only consume completed responses, just as the map itself does.
    try {
      if (await response.finished()) return false;
      if (response.ok()) await response.json();
      return true;
    } catch {
      return false;
    }
  }, { timeout: 30_000 });
}

async function renderedData(page: Page, response: Response): Promise<MapData> {
  expect(response.ok(), `${response.url()}: HTTP ${response.status()}`).toBeTruthy();
  const data = await response.json() as MapData;
  expect(data.type).toBe("FeatureCollection");
  expect(data.features.length, `No candidates: ${response.url()}`).toBeGreaterThan(0);
  expect(data.features.some((feature) => feature.properties.n_pairs > 0)).toBeTruthy();
  await expect(page.getByTestId("map-spinner")).toBeHidden();
  await expect(page.locator(".leaflet-overlay-pane path")).toHaveCount(data.features.length);
  await expect(page.locator(".leaflet-overlay-pane path").first()).toBeVisible();
  return data;
}

async function zoomIntoHotspot(page: Page, data: MapData): Promise<void> {
  const map = await page.locator(".leaflet-container").boundingBox();
  expect(map).not.toBeNull();
  const paths = page.locator(".leaflet-overlay-pane path");
  const ranked = data.features.map((feature, index) => ({ index, count: feature.properties.n_pairs }))
    .sort((a, b) => b.count - a.count);
  for (const { index } of ranked) {
    const path = paths.nth(index);
    const box = await path.boundingBox();
    if (!box || !map) continue;
    // Clip cells to the map: a coarse density tile can extend off screen.
    const left = Math.max(box.x, map.x + 80);
    const right = Math.min(box.x + box.width, map.x + map.width - 80);
    const top = Math.max(box.y, map.y + 150);
    const bottom = Math.min(box.y + box.height, map.y + map.height - 100);
    if (right <= left || bottom <= top) continue;
    const point = { x: (left + right) / 2, y: (top + bottom) / 2 };
    // The filter panel and dialogs can cover otherwise visible SVG paths.
    const receivesPointer = await path.evaluate(
      (element, { x, y }) => document.elementFromPoint(x, y) === element,
      point,
    );
    if (!receivesPointer) continue;
    await page.mouse.dblclick(point.x, point.y);
    return;
  }
  throw new Error("No populated density cell can receive a click");
}

test("every available country renders density and candidate line zones", async ({ browser, request }, testInfo) => {
  const catalog = await request.get("/countries");
  expect(catalog.ok(), "Country catalog must load").toBeTruthy();
  const { countries } = await catalog.json() as CountriesResponse;
  expect(countries.length, "Country catalog must not be empty").toBeGreaterThan(0);
  test.setTimeout(30_000 + countries.length * 120_000);

  for (const country of countries) {
    const context = await browser.newContext({ baseURL: testInfo.project.use.baseURL });
    const page = await context.newPage();
    page.setDefaultTimeout(15_000);
    try {
      await test.step(country.id, async () => {
        await page.addInitScript((id) => {
          localStorage.setItem("lang", "en");
          localStorage.setItem("country", id);
          localStorage.setItem("newsletterPrompted", "1");
          // Check terrain availability regardless of protected-area coverage.
          localStorage.setItem("restrictionAreaMode", "informative");
        }, country.id);
        // Ignore the app's preliminary Spain viewport; observe the country fit.
        const [west, , east] = country.bounds_lonlat;
        const [initial] = await Promise.all([
          mapResponse(page, country.id, (west + east) / 2),
          page.goto("/", { waitUntil: "domcontentloaded" }),
        ]);
        await page.getByRole("button", { name: "I understand" }).click();
        let response = initial;

        // Very small countries may initially fit at zone zoom rather than density zoom.
        for (let i = 0; new URL(response.url()).pathname === "/zones" && i < 10; i += 1) {
          [response] = await Promise.all([
            mapResponse(page, country.id),
            page.getByRole("button", { name: "Zoom out" }).click(),
          ]);
        }
        expect(new URL(response.url()).pathname).toBe("/density");
        // Ireland can have candidates only below the default exposure filter.
        if (country.id === "ireland" && response.ok()
          && ((await response.json()) as DensityFeatureCollection).features.length === 0) {
          await page.getByTestId("filters-card").getByRole("slider").last().press("Home");
          [response] = await Promise.all([
            mapResponse(page, country.id),
            page.getByRole("button", { name: "Apply filters" }).click(),
          ]);
          await page.getByRole("button", { name: "Minimize panel" }).click();
        }
        let data = await renderedData(page, response);
        await testInfo.attach(`${country.id}-density`, { body: await page.screenshot(), contentType: "image/png" });

        // Follow actual rendered hotspots instead of hardcoding scouting coordinates.
        for (let i = 0; new URL(response.url()).pathname === "/density" && i < 20; i += 1) {
          [response] = await Promise.all([
            mapResponse(page, country.id),
            zoomIntoHotspot(page, data),
          ]);
          data = await renderedData(page, response);
        }
        expect(new URL(response.url()).pathname, "Zooming must reach candidate zones").toBe("/zones");
        await testInfo.attach(`${country.id}-zones`, { body: await page.screenshot(), contentType: "image/png" });
      }, { timeout: 110_000 });
    } catch (error) {
      await testInfo.attach(`${country.id}-failure`, { body: await page.screenshot(), contentType: "image/png" });
      expect.soft(error, `${country.id}: ${String(error)}`).toBeUndefined();
    } finally {
      await context.close();
    }
  }
});
