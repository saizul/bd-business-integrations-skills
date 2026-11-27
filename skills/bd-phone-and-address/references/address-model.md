# Bangladesh address model

> Administrative facts as of late 2026. New upazilas and name changes happen (2018
> spelling changes such as Chittagong -> Chattogram, Comilla -> Cumilla, Jessore ->
> Jashore, Bogra -> Bogura, Barisal -> Barishal). Use official sources for complete lists:
> the Bangladesh National Portal (bangladesh.gov.bd) and BBS geocodes.

## Hierarchy

| Level | Count (approx.) | Notes |
| --- | --- | --- |
| Division (বিভাগ) | 8 | Barishal, Chattogram, Dhaka, Khulna, Mymensingh, Rajshahi, Rangpur, Sylhet |
| District (জেলা / zila) | 64 | Built into `bd_district.py` |
| Upazila (উপজেলা) | about 495 | Rural sub-districts; the count grows over time |
| Thana (থানা) | more than upazilas | Police stations; in cities people use thana/area names |
| City corporation | 12 | Dhaka North and South, Chattogram, Gazipur, Narayanganj, Khulna, Rajshahi, Sylhet, Barishal, Rangpur, Cumilla, Mymensingh |
| Union / ward | thousands | Rarely needed for e-commerce |

Postcodes are 4 digits (Dhaka GPO 1000). They are optional for most couriers and many
customers do not know theirs; do not make them required.

## Couriers use their own geography

Pathao uses city -> zone -> area IDs; RedX uses delivery areas with IDs; Steadfast takes
a free-text address. Store the administrative district plus the courier-specific area ID
you selected, and refresh area lists from the courier APIs periodically.

## Form recommendations

- Phone: one field, `inputmode="tel"`, accept any format, normalise on the server.
- District: select (64 options, grouped by division, show "ঢাকা / Dhaka").
- Area: dependent select from the courier's area list, with "other" free text.
- Address line: free text, Bangla allowed, 200+ characters, ask for a landmark.
- Keep the customer's raw input next to the normalised values for support calls.
- NFC-normalise Unicode (`unicodedata.normalize("NFC", s)`, `s.normalize("NFC")`):
  Bangla `য়`, `ড়`, `ঢ়` can arrive composed or as letter + nukta.
- Convert Bangla digits (০-৯) to ASCII before validating phones and postcodes.

## Phone prefixes

| Prefix | Original operator |
| --- | --- |
| 013, 017 | Grameenphone |
| 014, 019 | Banglalink |
| 016 | Airtel (now part of Robi) |
| 018 | Robi |
| 015 | Teletalk |

`011` belonged to Citycell (shut down in 2016). `010` and `012` are not mobile
operator prefixes in use as of this writing; re-check BTRC announcements if new
prefixes are assigned. Mobile Number Portability lets subscribers keep the prefix when
changing operators.
