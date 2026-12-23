import { describe, expect, it } from "vitest";
import localizedSlugs from "../../../highliner/core/localized_slugs.json";
import { COLLECTION_SLUGS, ROUTES } from "./mapPath";
import { COUNTRY_SLUGS, regionSlugs } from "./placeSlugs";
import { seoForPath } from "./seo";

describe("shared localized slugs", () => {
  it("loads the same route and place slugs as the Python package JSON", () => {
    expect(ROUTES).toEqual(localizedSlugs.routes);
    expect(COLLECTION_SLUGS).toEqual(localizedSlugs.collection_slugs);
    expect(COUNTRY_SLUGS).toEqual(localizedSlugs.country_slugs);
    expect(regionSlugs("spain")).toEqual(localizedSlugs.region_slugs.spain);
  });
});

describe("seoForPath", () => {
  it("keeps the homepage canonical on the apex origin", () => {
    expect(seoForPath("/")).toMatchObject({
      canonical: "https://highlinescout.com",
      lang: "en",
    });
  });

  it("returns methodology metadata for localized how-it-works routes", () => {
    expect(seoForPath("/es/how-it-works")).toMatchObject({
      canonical: "https://highlinescout.com/es/how-it-works",
      lang: "es",
    });
  });

  it("keeps /map/{country} on a self-canonical unlocalized URL", () => {
    const page = seoForPath("/map/united-kingdom");
    expect(page.canonical).toBe("https://highlinescout.com/map/united-kingdom");
    expect(page.lang).toBe("en");
    expect(page.title).toContain("United Kingdom");
    expect(page.alternates).toEqual({
      ca: page.canonical,
      es: page.canonical,
      en: page.canonical,
      "x-default": page.canonical,
    });
    expect(page.canonical).not.toBe("https://highlinescout.com");
  });

  it("canonicalizes legacy underscore /map/{country} URLs to hyphenated slugs", () => {
    const page = seoForPath("/map/united_kingdom");
    expect(page.canonical).toBe("https://highlinescout.com/map/united-kingdom");
    expect(page.alternates["x-default"]).toBe(page.canonical);
  });

  it.each([
    ["ca", "/ca/mapa/espanya/colleccions/mes-exposats/catalunya"],
    ["es", "/es/mapa/espana/colecciones/mas-expuestos/cataluna"],
    ["en", "/en/map/spain/collections/most-exposed/catalonia"],
  ] as const)("returns localized collection metadata for %s", (lang, path) => {
    const page = seoForPath(path);
    expect(page.lang).toBe(lang);
    expect(page.canonical).toBe(`https://highlinescout.com${path}`);
    expect(page.alternates["x-default"]).toBe(
      "https://highlinescout.com/en/map/spain/collections/most-exposed/catalonia",
    );
    expect(page.alternates.ca).toContain("/ca/mapa/espanya/colleccions/");
    expect(page.title).not.toBe("HighlineScout | The smarter way to scout your next line");
    expect(page.canonical).not.toBe("https://highlinescout.com");
  });

  it("does not fall back to the homepage canonical for collection item URLs", () => {
    const page = seoForPath("/en/map/spain/collections/most-exposed/catalonia/zone-a");
    expect(page.canonical).toBe(
      "https://highlinescout.com/en/map/spain/collections/most-exposed/catalonia/zone-a",
    );
  });
});
