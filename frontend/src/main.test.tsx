import { render } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("./App", () => ({ App: () => <main>Map</main> }));

import { PublicApp } from "./main";

function renderPublicApp(pathname: string) {
  return render(<PublicApp pathname={pathname} />);
}

describe("PublicApp", () => {
  beforeEach(() => {
    window.localStorage.clear();
  });

  afterEach(() => {
    document.head.querySelectorAll("[data-seo]").forEach((node) => node.remove());
  });

  it("defaults the map to English with an apex canonical URL", () => {
    renderPublicApp("/");

    expect(document.documentElement.lang).toBe("en");
    expect(document.querySelector('link[rel="canonical"]')?.getAttribute("href")).toBe(
      "https://highlinescout.com/",
    );
    expect(document.querySelector('meta[property="og:image"]')?.getAttribute("content")).toBe(
      "https://highlinescout.com/social-card.png",
    );
    expect(document.querySelector('meta[property="og:image:width"]')?.getAttribute("content")).toBe(
      "1200",
    );
    expect(document.querySelector('meta[property="og:image:height"]')?.getAttribute("content")).toBe(
      "630",
    );
    expect(document.querySelector('meta[property="og:image:alt"]')?.getAttribute("content")).toBe(
      "Highline Scout logo on a forest-green background",
    );
    expect(document.querySelector('meta[name="twitter:card"]')?.getAttribute("content")).toBe(
      "summary_large_image",
    );
  });

  it.each([
    ["ca", "/ca/mapa/espanya/colleccions/mes-exposats/catalunya"],
    ["es", "/es/mapa/espana/colecciones/mas-expuestos/cataluna/zone-a"],
    ["en", "/en/map/spain/collections/most-exposed/catalonia/zone-a"],
  ])("opens a localized map link in %s", (lang, path) => {
    window.localStorage.setItem("lang", lang === "en" ? "ca" : "en");
    renderPublicApp(path);

    expect(document.documentElement.lang).toBe(lang);
  });

  it("renders localized methodology metadata without duplicating alternates", () => {
    renderPublicApp("/ca/how-it-works");

    expect(document.querySelectorAll('link[rel="alternate"][hreflang]')).toHaveLength(4);
    expect(document.querySelector('meta[name="twitter:site"]')).not.toBeInTheDocument();
    expect(document.querySelector('script[type="application/ld+json"]')?.textContent).toContain(
      '"@type":"WebApplication"',
    );
  });

  it("replaces duplicate unmarked titles, alternate links, and JSON-LD", () => {
    document.head.querySelectorAll("title").forEach((title) => title.remove());
    for (const text of ["Legacy title", "Another legacy title"]) {
      const title = document.createElement("title");
      title.textContent = text;
      document.head.append(title);
    }
    for (const lang of ["ca", "es", "en", "x-default"]) {
      const alternate = document.createElement("link");
      alternate.rel = "alternate";
      alternate.hreflang = lang;
      alternate.href = "https://old.example/";
      document.head.append(alternate);
    }
    const jsonLd = document.createElement("script");
    jsonLd.type = "application/ld+json";
    jsonLd.textContent = '{"@type":"Organization"}';
    document.head.append(jsonLd);

    renderPublicApp("/ca/how-it-works");

    expect(document.head.querySelectorAll("title")).toHaveLength(1);
    expect(document.head.querySelector("title")?.textContent).toBe(
      "Com funciona | Highline Scout",
    );
    for (const lang of ["ca", "es", "en", "x-default"]) {
      expect(
        document.head.querySelectorAll(`link[rel="alternate"][hreflang="${lang}"]`),
      ).toHaveLength(1);
    }
    expect(document.head.querySelectorAll('script[type="application/ld+json"]')).toHaveLength(1);
    expect(document.head.querySelector('script[type="application/ld+json"]')?.textContent).toContain(
      '"@type":"WebApplication"',
    );
  });
});
