import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { I18nProvider } from "@/lib/i18n";
import { LanguageSwitcher } from "./LanguageSwitcher";

describe("LanguageSwitcher crawlable links", () => {
  beforeEach(() => {
    window.localStorage.setItem("lang", "en");
    window.history.replaceState(
      null, "", "/en/map/spain/collections/most-exposed/catalonia",
    );
  });

  afterEach(() => {
    window.history.replaceState(null, "", "/");
  });

  it("renders localized collection hrefs and keeps SPA navigation on click", async () => {
    const user = userEvent.setup();
    render(
      <I18nProvider initialLang="en">
        <LanguageSwitcher />
      </I18nProvider>,
    );

    expect(screen.getByRole("link", { name: "Català" })).toHaveAttribute(
      "href",
      "/ca/mapa/espanya/colleccions/mes-exposats/catalunya",
    );
    expect(screen.getByRole("link", { name: "Español" })).toHaveAttribute(
      "href",
      "/es/mapa/espana/colecciones/mas-expuestos/cataluna",
    );

    await user.click(screen.getByRole("link", { name: "Català" }));
    expect(window.location.pathname).toBe(
      "/ca/mapa/espanya/colleccions/mes-exposats/catalunya",
    );
    expect(screen.getByRole("link", { name: "Català" })).toHaveAttribute(
      "aria-current",
      "page",
    );
  });
});
