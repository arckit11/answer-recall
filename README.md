# Answer Recall

Does a test harness notice when an AI agent breaks, and can saved answers be recalled when the docs
they quote change?

An agent answers questions about four dated versions of the Kubernetes documentation and quotes the
sentences it relied on. A harness grades it and blocks changes that make it worse. When the docs
move on, saved answers that may now be wrong are flagged for a person to approve a correction.

**This project is still being built.** See `PROGRESS.md`.

## Results

Deliberate breakages caught: <!-- claim:selftest.caught -->not measured<!-- /claim --> of
<!-- claim:selftest.run -->not measured<!-- /claim -->. False alarms on an unchanged agent:
<!-- claim:selftest.false_alarms -->not measured<!-- /claim -->.

Test cases reviewed by a person: <!-- claim:testset.reviewed -->not measured<!-- /claim -->.

## Data and licence

Documentation text is from [kubernetes/website](https://github.com/kubernetes/website) by The
Kubernetes Authors, licensed CC BY 4.0, with shortcodes rendered as plain text. This project is not
affiliated with Kubernetes or the CNCF. Model and library licences are in `docs/THIRD_PARTY.md`.
