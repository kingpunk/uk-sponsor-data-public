# UK Sponsor Data

Normalised public JSON of the UK Home Office Register of Licensed Sponsors, served as a zero-cost CDN via GitHub raw URLs.

## Data Source

Data is sourced from the [Register of Licensed Sponsors (Workers)](https://www.gov.uk/government/publications/register-of-licensed-sponsors-workers) published by the UK Home Office.

The raw CSV is not committed to this repository. Download the latest version directly from the GOV.UK link above before running the conversion script.

## JSON Schema

Each entry in `data/sponsors.json` is keyed by the normalised organisation name (lowercase, punctuation stripped, common suffixes removed):

```json
{
  "company name": {
    "name": "Company Name Limited",
    "country": "United Kingdom",
    "routes": ["Skilled Worker", "Student"]
  }
}
```

**Fields:**

| Field | Type | Description |
|-------|------|-------------|
| `name` | string | Original organisation name from the register (display use) |
| `country` | string | Always `"United Kingdom"` in v1 |
| `routes` | array of strings | Sponsorship routes the organisation is licensed for |

**Key normalisation:** When an organisation trades under a different name (`t/a`), both the trading name and the legal name are stored as keys pointing to the same entry.

## Usage

Fetch the latest sponsors data directly from the raw GitHub URL:

```
https://raw.githubusercontent.com/kingpunk/uk-sponsor-data-public/main/data/sponsors.json
```

Example lookup in JavaScript:

```javascript
const res = await fetch('https://raw.githubusercontent.com/kingpunk/uk-sponsor-data-public/main/data/sponsors.json');
const sponsors = await res.json();
const entry = sponsors['google'];
// { name: 'Google UK Limited', country: 'United Kingdom', routes: ['Skilled Worker'] }
```

## Files

| File | Description |
|------|-------------|
| `scripts/convert.py` | Converts the raw CSV to normalised JSON |
| `data/sponsors.json` | Normalised sponsor data (output) |
| `data/meta.json` | SHA-256 hash, generation date, entry count |

## Meta Schema

`data/meta.json` records the last successful conversion run:

```json
{
  "hash": "<sha256 of sponsors.json content>",
  "generated_at": "YYYY-MM-DD",
  "entry_count": 12345
}
```

Raw URL: `https://raw.githubusercontent.com/kingpunk/uk-sponsor-data-public/main/data/meta.json`
