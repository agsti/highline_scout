"""Localized names for scouting-zone collections."""

from pathlib import Path

# Readable regional names for Spain, in Catalan, Spanish and English.
_SPAIN_REGIONS = {
    "andalucia": ("Andalusia", "Andalucía", "Andalusia"),
    "aragon": ("Aragó", "Aragón", "Aragon"),
    "asturias": ("Astúries", "Asturias", "Asturias"),
    "canarias": ("les Canàries", "Canarias", "the Canary Islands"),
    "cantabria": ("Cantàbria", "Cantabria", "Cantabria"),
    "castilla_la_mancha": (
        "Castella-la Manxa", "Castilla-La Mancha", "Castilla-La Mancha",
    ),
    "castilla_y_leon": ("Castella i Lleó", "Castilla y León", "Castile and León"),
    "catalonia": ("Catalunya", "Cataluña", "Catalonia"),
    "comunitat_valenciana": (
        "la Comunitat Valenciana", "la Comunidad Valenciana", "the Valencian Community",
    ),
    "extremadura": ("Extremadura", "Extremadura", "Extremadura"),
    "galicia": ("Galícia", "Galicia", "Galicia"),
    "illes_balears": (
        "les Illes Balears", "las Islas Baleares", "the Balearic Islands",
    ),
    "la_rioja": ("La Rioja", "La Rioja", "La Rioja"),
    "murcia": ("Múrcia", "Murcia", "Murcia"),
    "navarra": ("Navarra", "Navarra", "Navarre"),
    "pais_vasco": ("el País Basc", "el País Vasco", "the Basque Country"),
}


def _of(name: str, *, elide: bool = False) -> str:
    if name.startswith("el "):
        return f"del {name[3:]}"
    if elide and name[0].lower() in "aeiouàèéíòóú":
        return f"d’{name}"
    return f"de {name}"


def _region_names(region: Path) -> tuple[str, str, str]:
    fallback = region.name.replace("_", " ").replace("-", " ").title()
    names = (fallback, fallback, fallback)
    if region.parent.name == "spain":
        names = _SPAIN_REGIONS.get(region.name, names)
    display_name = region / "display_name"
    if display_name.is_file() and (
        label := display_name.read_text(encoding="utf-8").strip()
    ):
        names = (label, label, label)
    return names


def exposure_names(region: Path) -> dict[str, str]:
    ca, es, en = _region_names(region)
    return {
        "ca": f"Els spots més exposats {_of(ca, elide=True)}",
        "es": f"Los spots más expuestos {_of(es)}",
        "en": f"The most exposed spots in {en}",
    }


def river_names(region: Path) -> dict[str, str]:
    ca, es, en = _region_names(region)
    return {
        "ca": f"Spots prop de rius a {ca}",
        "es": f"Spots cerca de ríos en {es}",
        "en": f"Spots near rivers in {en}",
    }
