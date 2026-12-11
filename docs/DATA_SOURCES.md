# Data sources, coverage and limitations

Checked against the live sources on **11 December 2026**.

## Price categories

| price_type | Meaning | Used for |
|---|---|---|
| `mandi` | APMC market wholesale price (min / max / modal) | Arecanut, cocoa (AGMARKNET) |
| `farmgate` | Price paid to growers | Coffee Board raw (uncured) coffee, Karnataka |
| `auction` | Auction clearing price | Coffee Board ICTA auction, Bengaluru |
| `international_benchmark` | ICE / ICO prices | Not ingested. If ever added, stored only as a labelled converted reference |

Series are always built from one commodity + variety + grade + product form + price type + unit.

## Arecanut — AGMARKNET via data.gov.in (licence: GODL-India)

* Today's prices: resource `9ef84268-d588-465a-a308-a864a43d0070` (only the current day). On 11 Dec 2026 it held
  12 Karnataka arecanut rows, e.g. Shikaripura Rashi ₹46,900/quintal, Holalkere ₹25,001/quintal.
* History: resource `35985678-0d79-46b4-9ed6-6f13308a1d24` "Variety-wise Daily Market Prices Data of Commodity":
  **2,58,807** Karnataka arecanut records, earliest seen 2014. Chitradurga district alone: 13,257 records.
* Varieties reported include Rashi, Bette, Api, Gorabalu, Chali, Sippegotu, Red, EDI, Arecanut-Husk, Other.
* District names follow AGMARKNET spellings (e.g. "Davangere").
* **2001–2013**: not in this API. Candidates: AGMARKNET portal downloads, CEDA Ashoka mirror (2001–Feb 2022,
  CSV). These can be loaded with the CSV/Excel importer (`python -m kci.ingestion.run import file.csv`).
* **Limits**: the public demo key returns at most 10 rows per request; a free personal key is required.
* **Access**: api.data.gov.in and agmarknet.gov.in refused connections from a US cloud server on 11 Dec 2026 but
  worked from India. `.github/workflows/connectivity.yml` tests whether GitHub's servers can reach them.
* **Quality**: some rows look implausible (e.g. Chitradurga "api" rising from ₹20,330 to ₹60,000 within six months
  of 2014). Rows are stored as published; obvious errors (min > max, modal outside range, zero, future date) are
  rejected and listed on the Data Health page.

Priority markets: a market appears only if AGMARKNET has rows for it. Markets in the brief that have not
reported will show no data rather than an estimate.

## Arabica coffee — Coffee Board of India

* data.gov.in has **no** Karnataka coffee rows (only Kerala: Wayanad, Idukki), and AGMARKNET "Coffee" does not say
  Arabica or Robusta, so it is not used.
* Daily Coffee Market Report (PDF, coffeeboard.gov.in/Market_Info.aspx). From each report:
  * *Raw Coffee Price (Karnataka)*: Arabica Parchment and Arabica Cherry ranges in ₹/50 kg (10 Dec 2026:
    ₹21,500–22,000 and ₹10,500–12,000). Stored as farmgate, state-level, min/max only (no modal is invented;
    charts use the range midpoint and label it).
  * *ICTA auction prices* ₹/kg by grade (AA, PB, A, B, C, AAA, BBB) and crop year. Grade names are taken from the
    table's column headers.
* Units: shown as ₹/kg (₹/50 kg ÷ 50); originals kept in `original_*` columns.
* History: Coffee Board "Database on Coffee" PDFs have monthly farmgate prices for Chikkamagaluru, Sakleshpur and
  Madikeri (from 2016 in the July 2023 edition) and ICTA monthly averages from 2010. These are monthly, not daily,
  and are not yet imported. Daily history starts from the first daily report collected.
* The report's ICE futures and ICO indicator prices are international benchmarks and are not shown as local prices.

## Cocoa

* No Karnataka cocoa rows on data.gov.in (current or historical) as of 11 Dec 2026. Only Pulpally (Wayanad, Kerala).
* CAMPCO, the main Karnataka cocoa buyer, does not publish a price table on its website.
* No official daily Karnataka wet/dry cocoa price source has been found. The cocoa adapter keeps checking AGMARKNET.
* Wet and dry beans are separate product forms. No wet-to-dry conversion is applied. AGMARKNET cocoa rows are
  stored as "as reported (wet/dry not specified)".
