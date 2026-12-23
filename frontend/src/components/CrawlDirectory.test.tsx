import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { fetchCollections, fetchCountries } from "@/lib/api";
import { I18nProvider } from "@/lib/i18n";
import { CrawlDirectory } from "./CrawlDirectory";

vi.mock("@/lib/api", () => ({
  fetchCollections: vi.fn(),
  fetchCountries: vi.fn(),
}));

describe("CrawlDirectory", () => {
  beforeEach(() => {
    window.localStorage.setItem("lang", "en");
    vi.mocked(fetchCountries).mockResolvedValue([
      { id: "spain", display_name: "Spain", bounds_lonlat: [0, 0, 1, 1] },
      { id: "france", display_name: "France", bounds_lonlat: [0, 0, 1, 1] },
    ]);
    vi.mocked(fetchCollections).mockImplementation(async (country: string) => {
      if (country === "spain") {
        return [{
          kind: "exposure",
          region: "catalonia",
          name: "The most exposed spots in Catalonia",
          names: { en: "The most exposed spots in Catalonia" },
          center: [1, 42],
        }];
      }
      return [];
    });
  });

  it("renders crawlable country and collection links", async () => {
    render(
      <I18nProvider initialLang="en">
        <CrawlDirectory visible />
      </I18nProvider>,
    );

    expect(await screen.findByRole("link", { name: "Spain" })).toHaveAttribute(
      "href",
      "/map/spain",
    );
    expect(screen.getByRole("link", { name: "France" })).toHaveAttribute(
      "href",
      "/map/france",
    );
    expect(
      await screen.findByRole("link", { name: "The most exposed spots in Catalonia" }),
    ).toHaveAttribute("href", "/en/map/spain/collections/most-exposed/catalonia");
    expect(screen.getByRole("link", { name: "How it works (EN)" })).toHaveAttribute(
      "href",
      "/en/how-it-works",
    );
  });

  it("keeps SPA navigation on a plain country click", async () => {
    const user = userEvent.setup();
    const onCountryNavigate = vi.fn();
    render(
      <I18nProvider initialLang="en">
        <CrawlDirectory visible onCountryNavigate={onCountryNavigate} />
      </I18nProvider>,
    );

    await user.click(await screen.findByRole("link", { name: "Spain" }));
    expect(onCountryNavigate).toHaveBeenCalledWith("spain");
  });
});
