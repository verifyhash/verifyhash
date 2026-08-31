"""The version of ``verifyhash-einvoice`` that PyPI actually serves today.

``einvoice.__version__`` is the version of the *repository checkout* — the
code in this working tree, which is normally one release AHEAD of anything a
reader can install. ``PUBLISHED_VERSION`` is the other number: the newest
release that ``pip install verifyhash-einvoice`` really hands you.

Every PUBLIC-FACING surface that answers "what version is this software?" for
somebody who has not cloned the repo — the JSON-LD
``SoftwareApplication.softwareVersion`` on the landing pages, and the
``og:image:alt`` / share-card facts line that search engines and AI assistants
read — MUST advertise THIS constant, not ``einvoice.__version__``. A page that
names a version the install command cannot deliver is a false claim, and this
product treats an underclaim and an overclaim as equally damaging.

Prose that explicitly describes the checkout ("the build served here is X",
"repository checkout at einvoice X") is a different sentence about a different
thing and correctly keeps using ``einvoice.__version__``.

MAINTENANCE: bump this in the SAME sitting as a PyPI upload — the moment
``twine upload`` succeeds, this file is stale and the public pages start
UNDERclaiming. ``REPUBLISH-PYPI.md`` carries the same instruction in its
runbook. ``test_site.py`` enforces ``PUBLISHED_VERSION <= einvoice.__version__``
so this can never run ahead of the engine.

This module lives OUTSIDE the installed package (a sibling of ``gen_site.py``,
not inside ``einvoice/einvoice/``) on purpose: it is a fact about the
publishing state of the project, not about the library, and it must not ship
in the wheel.

Last checked against https://pypi.org/project/verifyhash-einvoice/ on
2026-08-31: newest release 0.2.9, uploaded 2026-07-30.
"""

PUBLISHED_VERSION = "0.2.9"

__all__ = ["PUBLISHED_VERSION"]
