What changed that week in this archive's copy of OPM's public database of federal union contracts, sent only when something changed; written entirely by code.

- Data: [OPM's database](https://www.opm.gov/cba/), refreshed weekly ([refresh.py](https://github.com/abigailhaddad/opm-cba-archive/blob/main/scripts/refresh.py)) into [one table](https://github.com/abigailhaddad/opm-cba-archive/blob/main/data/cba_agreements.csv), with the files [on Hugging Face](https://huggingface.co/datasets/abigailhaddad/opm-cba-agreements)
- Comparison: what counts as a change, and which of OPM's fields are compared ([changes.py](https://github.com/abigailhaddad/opm-cba-archive/blob/main/cba_digest/changes.py))
- Termination flags: this archive's, not OPM's, each from recorded sources ([data/terminations](https://github.com/abigailhaddad/opm-cba-archive/tree/main/data/terminations))
- Order: which kind of change leads the email ([changes.py](https://github.com/abigailhaddad/opm-cba-archive/blob/main/cba_digest/changes.py), [render.py](https://github.com/abigailhaddad/opm-cba-archive/blob/main/cba_digest/render.py))
- Caveat: a removal from OPM's listing is not evidence an agreement ended; OPM doesn't say why, and its database holds what agencies submit.
- Caveat: a termination flag is a lead to check, not a finding; court rulings can change an agreement's status before the flag catches up.
