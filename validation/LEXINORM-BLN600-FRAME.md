# BLN600 v2 newspaper source frame

BLN600 v2 supplies 600 uniquely paired OCR excerpts and manual transcriptions from six historical newspaper families. The provisional holdout contains **580 excerpts from 271 publication-date groups and three newspaper families**. The other three families contain 20 excerpts. This split groups successive names of the same newspaper before assignment. The three holdout families are the units for any generalization across publication families. The 580 excerpts cannot stand in for 580 independent sources. [Provider version record](https://api.figshare.com/v2/articles/25439023/versions/2) · [Corpus article and Table 1](https://aclanthology.org/2024.lrec-main.219.pdf#page=5) · [Frozen frame](lexinorm-bln600-frame.json)

## Pairing and grouping

The 68,051,422-byte ZIP is Figshare file 49365928. Its full-byte MD5 agrees with the provider digest and its SHA-256 is recorded in the frame. There are 1,806 central-directory entries, comprising 1,800 data members, three directory entries and three supporting files. The intake opened the central directory and read only `metadata.json`, `readme.md` and `LICENSE`. Both supporting documents match the corresponding provider checksums. The OCR, reference and image payloads stayed sealed. [Provider file record](https://doi.org/10.15131/shef.data.25439023.v2)

The OCR and reference filename stems and image stems are the ten-digit Gale short IDs. The metadata maps each short ID to a collection-prefixed full Gale ID, publication label and date. All four sources contain 600 distinct IDs. There are zero missing sides and zero ambiguous or duplicate ID groups. More than one excerpt can come from a newspaper on the same date. The current conservative grouping key is newspaper family and issue date. A finer edition discriminator is absent from this intake. There were zero exact publication dates shared between different title families in this sample. Version 2 fixes Gale document IDs for the 1861-06-30 and 1871-06-11 issues of Lloyd's Weekly Newspaper. The frame uses the corrected version exclusively. [Provider readme](https://ndownloader.figshare.com/files/49365925)

Gale's catalogue identifies *Lloyd's Weekly London Newspaper* and *Lloyd's Weekly Newspaper* as successive titles of one newspaper. The source metadata gives them two labels. Their 20 and 340 excerpts share a family in the split. [Gale reel listing](https://assets.cengage.com/gale/psm/1003000R.pdf#page=60)

| Newspaper family | Publication dates | Excerpts | Assignment |
| --- | ---: | ---: | --- |
| The Era | 4 | 8 | Holdout |
| The Illustrated Police News etc | 55 | 212 | Holdout |
| Lloyd's Weekly Newspaper, including the London title | 212 | 360 | Holdout |
| The Morning Chronicle | 13 | 13 | Other |
| Daily News | 1 | 1 | Other |
| The Charter | 4 | 6 | Other |

## Reservation and overlap

Normalize the title with HTML entity decoding, Unicode NFKC, case folding and alphanumeric tokenization. Resolve the documented Lloyd title continuation before ordering families. Sort the canonical family keys by SHA-256 of the UTF-8 string `lexinorm-bln600-v2-title-reservation-v1`, a line feed and the family key. Break a digest tie by the family key. Assign the first half, rounded down, to the holdout. Eligibility and assignment used no corpus text, outcome counts, article counts or crime labels. The 580 versus 20 excerpt imbalance follows from grouping whole titles. Report per-title outcomes and document the effect of this imbalance before any pooled interpretation.

The locator screen found zero literal long or short Gale aliases in the 478 ACL development locators, 471 ACL test locators and 48 ICDAR EN1 evaluation locators available locally. The ACL locators identify papers in the ACL Anthology. The ICDAR EN1 locators have numbered filenames and provide no publication titles, dates or Gale IDs. The competition release identifies EN1 as IMPACT material from the British Library. BLN600 came through Gale from British Library Newspapers. A shared institution and collection namespace differences leave issue, image and OCR-engine overlap with EN1 unresolved. The absence of matching locator strings cannot establish independent editions. [ICDAR reservation](lexinorm-icdar-english-reservation.json) · [Organizer source description](https://zenodo.org/records/3515403)

The holdout is reserved within BLN600 at the newspaper-family level. Cross-corpus source independence and model-training exposure remain open. The source paper describes a historical British newspaper collection selected for crime research. Before scoring, freeze the policy, preserve the input/reference separation and specify alignment for spelling and spacing, editorial changes and reflow. The release terms are CC BY-NC-ND 4.0. This record exports inventory aggregates and digests. [Corpus article](https://aclanthology.org/2024.lrec-main.219/) · [Provider terms](https://doi.org/10.15131/shef.data.25439023.v2)

## Replay

```powershell
uv run --no-project --with pyzipper==0.4.0 python -B validation/bln600_frame.py --archive .local-data/bln600/verified-BLN600-v2.zip --output .local-data/bln600/frame-replay.json
```

The replay requires the prior ACL source locator lists and ICDAR EN1 member inventory under `.local-data`. The result binds their normalized hashes. Planted tests cover duplicated and missing archive sides, a conflicting Gale alias, continued publication names and stable title assignment. [Replay implementation](bln600_frame.py)
