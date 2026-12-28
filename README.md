# pm-deslop

[![CI](https://github.com/guy-product/pm-deslop/actions/workflows/ci.yml/badge.svg)](https://github.com/guy-product/pm-deslop/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

Give it a draft and it strips the AI voice, then checks the rewrite's numbers, names, dates and links against the draft. It can miss a claim restated in other words ([known gaps](docs/fact-checks.md)).

- **Finds the stock phrases.** It scores the text 0 to 100 and makes the word swaps that cannot change meaning
- **Catches hallucinations.** A number, name, date or link the rewrite dropped or made up stops the text
- **Learns what you'd never say.** Your corrections and edits become rules
- **Cuts hard.** The target is 40% of a draft's words by default

## See it

```text
Before: Great question! In today's fast-paced world, every team needs reliable exports. The new nightly
        export for Brightwater Labs is not just faster, it's a game-changer: it finishes in 4 minutes ...
Score:  13 finding(s), score 42/100, FAIL
After:  The nightly export for Brightwater Labs now finishes in 4 minutes, down from 19.
Check:  every checked fact still present; "Five customers" where the notes say three is refused
```

Every command and its output: [docs/example.md](docs/example.md).

## Try it

```bash
claude plugin install pm-deslop --marketplace guy-product/pm-deslop
claude "/pm-deslop:deslop example"
```

## More

[Install](docs/install.md) · [How it works](docs/how-it-works.md) · [Example](docs/example.md) · [Rules](docs/rules.md) · [Config](docs/config.md) · [The gate](docs/gate.md) · [Voice profile](docs/voice.md) · [Automatic de-slop](docs/auto.md) · [Learning](docs/learning.md) · [Fact checks](docs/fact-checks.md) · [Trust](docs/privacy.md) · [Tests](plugins/pm-deslop/tests/README.md) · [Changelog](CHANGELOG.md) · [Credits](docs/credits.md)

MIT license, see [LICENSE](LICENSE). To add a rule or fix one, see [CONTRIBUTING.md](CONTRIBUTING.md).
