# Contributing to TailPrint Time

Pull requests are welcome. Run the tests first: `python -m pytest app/tests -q`
(they need the packages for your system in `app/`, plus `pytest` and `httpx`).

## Donation links

The official donation links are:

- https://paypal.me/CrescendoCoffeeTime
- https://ko-fi.com/coffeetime_with_crescendo (also the only entry of the GitHub Sponsor button)

**Every change to them needs verification by the upstream developer, [@Crescendo-BLYAT](https://github.com/Crescendo-BLYAT).**
That covers adding, removing, replacing or redirecting a donation link, and changing the check that guards them.

- A pull request that does any of this is merged only after the developer has said yes to that change. Passing
  tests or a general "merge when checks pass" is not enough.
- `.github/scripts/check_links.py` holds the approved links. The tests and `Release.cmd` run it, and a release
  is not built when a link differs.
- `Release.cmd` shows the links again before publishing, for the developer to check.
- `.github/CODEOWNERS` asks the developer to review changes to the guarded files.

The check finds ordinary changes, not every possible trick in code, so read the diff.

The GPL still lets anyone change the links in their own copy. These rules are about what goes into this repository
and its releases. Get TailPrint Time from [its releases page](https://github.com/Crescendo-BLYAT/tailprint-time/releases).
