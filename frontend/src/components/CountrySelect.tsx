import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { useI18n } from "@/lib/i18n";
import { countryMapPath } from "@/lib/mapPath";
import { isPlainLeftClick } from "@/lib/spaNavigation";
import type { CountryEntry } from "@/types/highliner";

interface CountrySelectProps {
  controlId: string;
  countries: CountryEntry[];
  country: string;
  onCountryChange: (country: string) => void;
  contentClassName?: string;
}

function countryLabel(entry: CountryEntry) {
  return entry.display_name ?? entry.id
    .replace(/[_-]+/g, " ")
    .replace(/\b[a-z]/g, (letter) => letter.toUpperCase());
}

export function CountrySelect({
  controlId,
  countries,
  country,
  onCountryChange,
  contentClassName,
}: CountrySelectProps) {
  const { t } = useI18n();

  return (
    <div>
      <label
        htmlFor={controlId}
        className="text-[11px] font-[650] uppercase tracking-[0.04em] text-muted-foreground"
      >
        {t("country")}
      </label>
      <Select
        value={country}
        onValueChange={onCountryChange}
        disabled={countries.length === 0}
      >
        <SelectTrigger
          id={controlId}
          aria-label={t("country")}
          className="mt-1.5 h-8"
        >
          <SelectValue />
        </SelectTrigger>
        <SelectContent className={contentClassName}>
          {countries.map((entry) => (
            <SelectItem key={entry.id} value={entry.id}>
              <a
                href={countryMapPath(entry.id)}
                onClick={(event) => {
                  if (!isPlainLeftClick(event)) return;
                  event.preventDefault();
                }}
              >
                {countryLabel(entry)}
              </a>
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
    </div>
  );
}
