# OPM collective bargaining agreements

An unofficial copy of every federal union contract in OPM's public database, with this archive's flags for which ones were terminated under the executive orders that removed agencies from collective bargaining, and the "Federal union contracts" email of the Federal Data Stories newsletter.

The flags are this archive's, not OPM's, and are leads to check, not findings. A removal from OPM's listing is not evidence an agreement ended.

## Links

- Data: [the agreements and their text on Hugging Face](https://huggingface.co/datasets/abigailhaddad/opm-cba-agreements); the table is [`data/cba_agreements.csv`](data/cba_agreements.csv), with counts in [`data/SUMMARY.md`](data/SUMMARY.md)
- Website, archive and sign-up: [Federal union contracts on Federal Data Stories](https://data-stories.abigailhaddad.com/cba/), with "How this is made" on the same page (written from [`methods/cba.md`](methods/cba.md))
- Source: [OPM's collective bargaining agreement database](https://www.opm.gov/cba/)

## How it works

- [`.github/workflows/weekly.yml`](.github/workflows/weekly.yml) runs [`scripts/refresh.py`](scripts/refresh.py): fetches OPM's listing, downloads new or changed files, extracts text, rebuilds the table and publishes to Hugging Face
- [`data/terminations/`](data/terminations/): the sources behind each flag, curated by hand; the refresh never edits it
- [`.github/workflows/cba_digest.yml`](.github/workflows/cba_digest.yml) runs [`cba_digest/`](cba_digest/): the weekly email of what changed, every word of it in [`config/cba.yaml`](config/cba.yaml)
- [`METHODS.md`](METHODS.md): how the archive was built, the flag definitions and how current court status is
- [`HANDOFF.md`](HANDOFF.md): what runs automatically and what a new owner has to change

## Running locally

```
pip install -r requirements.txt        # and poppler, for pdftotext
python3 scripts/fetch_listing.py
python3 scripts/refresh.py --dry-run --limit 3
python -m pytest -q tests
```

## License

The code is MIT (see [`LICENSE`](LICENSE)). The agreements are documents published by OPM; this is an unofficial copy.
