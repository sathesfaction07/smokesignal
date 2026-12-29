# Smokesignal

Reads a product's customer reviews and tells a safety team which products need a person to look, and why. Free word rules find reports of fires, shocks, injuries and faults. Two AI models on Amazon Bedrock then group the complaints and judge the risk. One report of someone being hurt always reaches a person, however good the average rating and whatever the AI says.

**Try it now, free and with no AWS account:**

```bash
pip install -r requirements.txt
python check.py sample_data/product_reviews_us.json --local
```

**Engagement readout:** [ENGAGEMENT.md](ENGAGEMENT.md) describes how this would be scoped, proven and rolled out for a customer, including what is not yet measured.

---

## The Problem

A shop has thousands of products and reviews arrive all day. A few mention battery fires, choking or injuries, often in passing and sometimes with four or five stars. Nobody can read them all, and star ratings hide them.

Not every complaint is equal. "Arrived late" is annoying. "Caught fire while charging" needs someone today. A useful system must tell these apart, spot patterns, and never lose the one report that matters among hundreds of happy ones.

---

## See it work

Three products, judged by their star rating and then by Smokesignal.

<picture>
  <source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="docs/demo/demo-dark-narrow.svg">
  <source media="(max-width: 600px)" srcset="docs/demo/demo-light-narrow.svg">
  <source media="(prefers-color-scheme: dark)" srcset="docs/demo/demo-dark-wide.svg">
  <img src="docs/demo/demo-light-wide.svg" width="860" alt="Smokesignal demo: spotting danger in customer reviews. The same scenes are written out below.">
</picture>

<details>
<summary>Read the demo as text</summary>

**1. Danger behind good stars.** Headphones, 20 reviews. One says: “Lovely sound, but one caught fire while charging.”

- *Going by the star rating:* 4.6 stars. **✗ Looks like a good product.**
- *With Smokesignal:* Reads the words, not just the stars. Main worry: safety. Flagged for a person to review. **✓ The review team gets an email.**

**2. A pattern of problems.** A gas alarm, eight reviews. One says: “This detector sat there silently. Dangerous product.”

- *Going by the star rating:* 2.5 stars. **✗ Poor, but it doesn’t say why.**
- *With Smokesignal:* 5 of 8 reviews report a problem. Flagged for removal. **✓ The most serious level, with the reasons listed.**

**3. Not every moan is a danger.** A desk lamp, four reviews. One says: “Came a week late, but the lamp is fine.”

- *Going by the star rating:* 4.2 stars. **✓ Fine.**
- *With Smokesignal:* “No issues detected — product looks good”. **✓ A late parcel isn’t a safety problem.**

One report of a fire is enough. Its own rules decide that, even with the paid AI switched off, as it is here. The AI can raise the level they set, but never lower it.

This is the real program with its paid AI switched off and no email sent: [run it yourself](docs/demo/run.py). The gas alarm is from the project's sample data. The other two products are invented.

</details>

## How It Works

**Stage 1: Triage (word rules, free).** [`agents/rules.py`](agents/rules.py) reads every review for five kinds of problem: safety, quality, packaging, not as described, and disappointment. It matches whole words only, and a denied problem ("never overheated") does not count. Safety is split in two:

- an **incident** says something happened: a fire, a shock, an injury, an alarm that stayed silent;
- a **concern** says something might: "sharp edges", "looks dangerous".

**Stage 2: Patterns (Amazon Nova Micro, about $0.001).** Groups the complaints into three to five themes. Reviews that mention danger go into the prompt first, so a long list can never push them out.

**Stage 3: Assessment (Claude Haiku 4.5, about $0.003).** Judges the risk as LOW, MEDIUM, HIGH or CRITICAL and explains why. It is shown the safety reports word for word.

**Stage 4: Action (fixed rules, free).**

| Level | Decision | Who hears |
|:--|:--|:--|
| CRITICAL | `FLAG_FOR_REMOVAL` | Email to the review team |
| HIGH | `FLAG_FOR_REVIEW` | Email to the review team |
| MEDIUM | `MONITOR` | A metric only |
| LOW | `APPROVE` | A metric only |

"Flag for removal" asks a person to consider removal. Nothing is removed automatically.

### The safety floor

The word rules set the lowest level a product may get. The AI can raise it but not lower it.

| What the reviews say | Lowest level |
|:--|:--|
| Two or more describe an incident | CRITICAL |
| One describes an incident | HIGH |
| One or more raise a concern | MEDIUM |

Without an incident, the share of reviews that complain decides: from 15% MEDIUM, from 25% HIGH, from 40% CRITICAL. Fewer than three complaints never go above MEDIUM, because two out of four is not a pattern. Mild complaints alone, such as dented boxes, stop at HIGH.

### When the AI is not available

If Bedrock is down, the daily budget is spent, or the AI's answer has no valid risk level, the word rules do stages 2 and 3. The result says so ("Assessed by the word rules, not AI") and why. Such a stand-in result is not kept for the day, so the next try can get the AI's answer.

---

## Running

### A file of reviews you already have

```bash
python check.py reviews.csv --local                    # word rules only: free, no AWS, no email
python check.py reviews.json --local --out results.json
python check.py reviews.csv                            # with the paid AI and email alerts
```

A CSV file needs the columns `asin` and `body`; `product_name`, `rating` and `title` are used if present. A JSON file looks like [`sample_data/product_reviews_us.json`](sample_data/product_reviews_us.json).

### The web page

```bash
python app.py            # then open http://localhost:5000
```

Enter product codes (ASINs) or product links and choose one of 25 marketplaces. The page shows each stage as it runs. Set `SMOKESIGNAL_LOCAL=1` to use the word rules only.

This route opens each product page in Chrome and reads the reviews shown there, 20 at most. **Read this first:** Amazon's conditions of use restrict automated access, and it may block it. The reader does not hide what it is or get around blocks. For real work, use a review feed you have the right to use, with `check.py`.

### With AWS

[SETUP.md](SETUP.md) covers model access, the CloudFormation stack for alerts and alarms, and removing it all again.

### The agent example

```bash
python -m agents.strands_agent
```

The same assessment written as an agent with the Strands Agents SDK: the model decides which of two tools to call. It is a separate example, not part of the pipeline, and needs AWS. Without it, the word rules answer.

---

## Settings

Environment variables, or a `.env` file in this folder:

| Variable | Default | Meaning |
|:--|:--|:--|
| `SMOKESIGNAL_LOCAL` | off | `1` means word rules only: no AI, no email, no AWS |
| `DAILY_BUDGET_USD` | `1.00` | Daily limit on AI spending; after it, the word rules take over |
| `SNS_TOPIC_ARN` | none | Where email alerts go. Without it, no email is sent and the result says so |
| `AWS_PROFILE`, `AWS_REGION` | none, `us-east-1` | Which AWS account and region |
| `HOST`, `PORT` | `127.0.0.1`, `5000` | Where the web page listens. There is no login, so only open it to others behind one |

---

## Testing

```bash
pytest                          # 190 tests, no AWS needed
python evaluate.py practice     # the word rules on 48 labelled reviews used to tune them
python evaluate.py held_back    # and on 36 kept back until the rules were settled
```

The word rules read all 36 kept-back reviews as labelled: 12 incidents, 4 concerns, 8 complaints and 12 harmless ones, including traps such as "it has not caught fire". **Treat that as a check that the rules work as designed, not as accuracy on real reviews.** The reviews are invented, and the same author wrote them and the rules. Real reviews will use words these rules do not know.

The tests run on Python 3.10 to 3.12 and on Windows. Bedrock, SNS and CloudWatch are replaced by stand-ins. The page reader was tried in a real browser against test pages, not against Amazon.

---

## Limits

- **The AI's judgement has not been measured.** That needs products a safety team has already investigated. [ENGAGEMENT.md](ENGAGEMENT.md) says how it would be done.
- **The word rules lean towards caution.** A cheerful review of a grill that "caught fire on the first match" would be flagged. A person sees the exact words and can dismiss it in seconds.
- **Mostly English.** The rules also know common incident words in German, French, Spanish and Italian, not checked by native speakers. Reviews they cannot read are counted and shown, and the product is not approved on them without the AI.
- **Reading product pages is fragile.** Any change to the page can break it.
- **Not tested at scale.** Results and spending are kept in files in `.cache/`, which suits one server, not several.
- **The budget is checked before each call**, so the last call of the day can pass the limit by a fraction of a cent.

---

## Decisions

**Two models, not one.** Grouping complaints is simple work, so a very cheap model does it. Judging risk is not, so a stronger one does that. See [ADR 001](docs/adr/001-two-model-strategy-nova-patterns-haiku-assessment.md).

**Rules around the AI, not only before it.** Rules decide what must never be missed (the floor) and what happens next (the action). The AI judges what lies between. The parts a safety team must be able to explain are fixed, tested and free.

**A stand-in answer instead of an error.** In safety work, no answer is worse than a cautious one. But it must be labelled, or an outage looks like good news. See [ADR 002](docs/adr/002-deterministic-fallbacks-not-user-errors.md).

**Email only for HIGH and CRITICAL.** People stop reading alerts that come for everything.

---

## Project Structure

```
app.py                      the web page's server
check.py                    checks a file of reviews
evaluate.py                 scores the word rules on labelled reviews
config.py                   models, prices, marketplaces
agents/rules.py             the word rules
agents/review_analyzer.py   the four stages and the safety floor
agents/review_fetcher.py    reads product pages with Chrome
agents/strands_agent.py     the separate agent example
monitoring/                 spending limit, same-day results, JSON logs
infra/cloudformation.yaml   alerts, alarms and a restricted AWS user
sample_data/                one sample product, and the labelled reviews
```

[ARCHITECTURE.md](ARCHITECTURE.md) goes deeper.

Not connected with or endorsed by Amazon. The sample reviews are invented.
