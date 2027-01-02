# Smokesignal

**The early warning that starts a recall.**

Before a product is recalled, customers have often said it already, in a review, sometimes with four stars. Smokesignal reads reviews as they come. One report of harm asks a person to look. A second report of the same kind opens a case: what happened, in the customers' own words, since when, and which lot it points at. A person decides. The notice they approve is written so that Stopsale, a project of mine that isn't public yet, can get the product off the shelves.

```bash
git clone https://github.com/sathesfaction07/smokesignal && cd smokesignal
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python early.py watch sample_data/early/reviews.csv --lots sample_data/early/lots.csv --out cases
```

```
SAUCE-500  Hollin Farm Tomato & Basil Sauce 500 g  (4.4 stars, 266 reviews)
  CASE OPENED on 2026-06-09: something in it that doesn't belong, 6 reports
    2026-06-03  4 stars  HF26123: "Lovely sauce as always, but there was a sliver of glass in the last jar."
    2026-06-09  1 stars  HF26123: "Found a piece of glass in my pasta. I nearly swallowed it."
    2026-06-14  2 stars  lot unknown: "Something crunched. It turned out to be glass."
    and 3 more, in the case file
  Points at lot HF26123: 5 of the reports, but only 13% of what was sold

SOUP-400  Hollin Farm Lentil Soup 400 g  (4.5 stars, 171 reviews)
  LOOK: 1 report(s) of harm, no two alike in 90 days. The last: "I burned my hand on the pan, my own fault."

OATS-1K  Marrow & Vane Rolled Oats 1 kg  (4.4 stars, 120 reviews)
  nothing to report
```

The sauce still has 4.4 stars, so nobody watching stars would have noticed. Then a person decides:

```bash
python early.py approve cases/SAUCE-500.json --by "R. Vale" --class II --lots HF26123
```

That writes a notice with the same fields as the public FDA entries. Stopsale's own code, unchanged, reads it and blocks that one lot out of 21 lines of stock: [scripts/hand_to_stopsale.py](scripts/hand_to_stopsale.py). The shop, its foods and its reviews are [made up](sample_data/make_early.py).

## With your own reviews

- **Reviews:** a CSV file with `asin` (any product code), `date` and `body`. Better with `product_name`, `rating`, `title`, and `lot` if your order records know it. A lot that a customer copies from the pack is found too.
- **Lots:** a CSV file with `asin`, `lot` and `units` sold, and `best_by` and `firm` for the notice.

It is free, uses word rules and no AI, and nothing leaves your computer. It never decides a recall, and it can't leave out a lot that has reports unless the person says why.

## How early is it?

In a [made-up shop](scripts/how_early.py) one lot of 1,200 packs is bad and sells out in 30 days. Three in ten buyers of a bad pack write a review, and a quarter of those use words the rules don't know. This is how often there was a warning within 60 days, and how long it usually took:

| | 1 pack in 20 is bad | 1 in 100 | 1 in 333 | Products with nothing wrong that get one in a year |
|:--|:--|:--|:--|--:|
| A report of harm: a person looks | 100%, 10 days | 92%, 22 days | 47%, 23 days | 33% |
| **A case is opened** | **98%, 16 days** | **78%, 32 days** | **19%, 36 days** | **2%** |
| The star average falls by half a star | 98%, 20 days | 63%, 28 days | 41%, 29 days | 86% |
| The star average falls by a whole star | 62%, 32 days | 4% | 1% | 5% |

- **It is no miracle.** When 1 pack in 100 is bad, the case usually opens after the lot is sold out. It then helps the people who still have a jar at home, not the shelf.
- **Rare faults are mostly missed**, because hardly anyone writes. Reviews can't replace testing and complaints lines.
- Of 201 cases, 144 named the bad lot, 57 named none, and none named a wrong one.
- The shop is a simulation, and its numbers are my assumptions. It shows how the rules behave, not how early a real recall would start. [Full output](results/how_early.txt).

---

# Judging one product

This part came first. It needs no dates and no lots.

Reads a product's customer reviews and tells a safety team which products need a person to look, and why. Free word rules find reports of fires, shocks, injuries and faults. Two AI models on Amazon Bedrock then group the complaints and judge the risk. One report in which they find that someone was hurt is enough to alert a person, however good the average rating.

**Measured on real reports:** out of 60 reports of crashes, fires and injuries in cars, the free AI passed 52 on to a person. The word rules alone passed on 19. Out of 60 reports without harm, it raised 6 false alarms. [How it was tested, and what went wrong first](docs/ai-measurement.md)

**Try it now, free and with no AWS account:**

```bash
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

**Stage 1: Triage (word rules, free, then an AI reader).** [`agents/rules.py`](agents/rules.py) reads every review for five kinds of problem: safety, quality, packaging, not as described, and disappointment. It matches whole words only, and a denied problem ("never overheated") does not count. Safety is split in two:

- an **incident** says something happened: a fire, a shock, an injury, an alarm that stayed silent;
- a **concern** says something might: "sharp edges", "looks dangerous".

The rules know phrases, not meaning. So the AI then reads every review in which they found no harm, one at a time ([`agents/reader.py`](agents/reader.py), Amazon Nova Micro, about $0.0006 for 20 reviews). It says what harm the review names and whether it really happened. "My car went through the fence" counts. "It almost hit me" does not. If the AI says harm happened, it is asked a second time, with harmless answers such as "it stalled" on the list. Without that, it took breakdowns for crashes.

**Stage 2: Patterns (Amazon Nova Micro, about $0.001).** Groups the complaints into three to five themes. Reviews that mention danger go into the prompt first, so a long list can never push them out.

**Stage 3: Assessment (Claude Haiku 4.5, about $0.003).** Weighs the risk as LOW, MEDIUM, HIGH or CRITICAL and explains why, between two limits that stage 1 sets. It is shown the safety reports word for word.

**Stage 4: Action (fixed rules, free).**

| Level | Decision | Who hears |
|:--|:--|:--|
| CRITICAL | `FLAG_FOR_REMOVAL` | Email to the review team |
| HIGH | `FLAG_FOR_REVIEW` | Email to the review team |
| MEDIUM | `MONITOR` | A metric only |
| LOW | `APPROVE` | A metric only |

"Flag for removal" asks a person to consider removal. Nothing is removed automatically.

### The safety floor

What the reviews say sets the lowest level a product may get, whether the word rules found it or the AI read it. No AI can lower it.

| What the reviews say | Lowest level |
|:--|:--|
| Two or more describe an incident | CRITICAL |
| One describes an incident | HIGH |
| One or more raise a concern | MEDIUM |

Without an incident, the share of reviews that complain decides: from 15% MEDIUM, from 25% HIGH, from 40% CRITICAL. Fewer than three complaints never go above MEDIUM, because two out of four is not a pattern. Mild complaints alone, such as dented boxes, stop at HIGH.

**An AI's opinion alone alerts nobody.** HIGH and CRITICAL need a review that says harm happened, or enough complaints. Without either, the AI's assessment stops at MEDIUM.

### When the AI is not available

If Bedrock is down, the daily budget is spent, or the AI's answer has no valid risk level, the word rules do its work. The result says so ("Assessed by the word rules, not AI") and why. Such a stand-in result is not kept for the day, so the next try can get the AI's answer.

---

## Running

### A file of reviews you already have

```bash
python check.py reviews.csv --local                    # word rules only: free, no AWS, no email
python check.py reviews.json --local --out results.json
python check.py reviews.csv --ollama                   # free AI on this computer: no AWS, no email
python check.py reviews.csv                            # with the paid AI and email alerts
```

For `--ollama`, install [Ollama](https://ollama.com) and run `ollama pull qwen3:8b` once (5 GB). On a laptop without a graphics card it needs about 15 seconds for each review, and twice as long for one that seems to report harm.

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
| `SMOKESIGNAL_AI` | `bedrock` | `ollama` means a free AI on this computer: no AWS, no email, and no review leaves it |
| `OLLAMA_MODEL`, `OLLAMA_URL`, `OLLAMA_TIMEOUT` | `qwen3:8b`, `http://127.0.0.1:11434`, `300` | Which free model, where it runs, and how many seconds one answer may take |
| `DAILY_BUDGET_USD` | `1.00` | Daily limit on AI spending; after it, the word rules take over |
| `SNS_TOPIC_ARN` | none | Where email alerts go. Without it, no email is sent and the result says so |
| `AWS_PROFILE`, `AWS_REGION` | none, `us-east-1` | Which AWS account and region |
| `HOST`, `PORT` | `127.0.0.1`, `5000` | Where the web page listens. There is no login, so only open it to others behind one |

---

## Testing

```bash
pytest                          # 284 tests, no AWS needed
python evaluate.py practice     # the word rules on 48 labelled reviews used to tune them
python evaluate.py held_back    # and on 36 kept back until the rules were settled
```

The food reviews in `sample_data/food_reviews.json` (16 for practice, 20 kept back) are tested as well, and all are read as labelled.

The word rules read all 36 kept-back reviews as labelled: 12 incidents, 4 concerns, 8 complaints and 12 harmless ones, including traps such as "it has not caught fire". **Treat that as a check that the rules work as designed, not as accuracy on real reviews.** The reviews are invented, and the same author wrote them and the rules. Real reports do use words these rules do not know: of 60 real reports of harm in cars, they found 19.

The tests run on Python 3.10 to 3.12 and on Windows. Bedrock, SNS and CloudWatch are replaced by stand-ins. The page reader was tried in a real browser against test pages, not against Amazon.

---

## Limits

- **The AI misses some harm.** In the test on real reports it was 8 of 60. It was tested on one free model and on reports about cars, not on shop reviews. The paid models have not been measured.
- **The test needed two tries.** The first repair of the AI step raised 18 false alarms in 60 and failed its mark. The numbers above are from the second, on new reports.
- **The word rules lean towards caution.** A cheerful review of a grill that "caught fire on the first match" would be flagged. A person sees the exact words and can dismiss it in seconds.
- **Mostly English.** The rules also know common incident words in German, French, Spanish and Italian, not checked by native speakers. Reviews they cannot read are counted and shown, and the product is not approved on them without the AI.
- **Reading product pages is fragile.** Any change to the page can break it.
- **Not tested at scale.** Results and spending are kept in files in `.cache/`, which suits one server, not several.
- **The budget is checked before each call**, so the last call of the day can pass the limit by a fraction of a cent.

---

## Decisions

**Two models, not one.** Grouping complaints is simple work, so a very cheap model does it. Judging risk is not, so a stronger one does that. See [ADR 001](docs/adr/001-two-model-strategy-nova-patterns-haiku-assessment.md).

**The AI reads, code decides.** The AI says what each review reports. Rules decide what that means and what happens next. See [ADR 004](docs/adr/004-the-ai-reads-code-decides.md). The parts a safety team must be able to explain are fixed, tested and free.

**A stand-in answer instead of an error.** In safety work, no answer is worse than a cautious one. But it must be labelled, or an outage looks like good news. See [ADR 002](docs/adr/002-deterministic-fallbacks-not-user-errors.md).

**Email only for HIGH and CRITICAL.** People stop reading alerts that come for everything.

---

## Project Structure

```
app.py                      the web page's server
early.py                    the early warning: from reviews to a case to a notice
check.py                    checks a file of reviews
evaluate.py                 scores the word rules on labelled reviews
config.py                   models, prices, marketplaces
agents/rules.py             the word rules
agents/reader.py            the AI that reads each review
agents/ollama.py            the free AI on this computer
agents/review_analyzer.py   the four stages and the two limits
agents/review_fetcher.py    reads product pages with Chrome
agents/strands_agent.py     the separate agent example
monitoring/                 spending limit, same-day results, JSON logs
infra/cloudformation.yaml   alerts, alarms and a restricted AWS user
sample_data/                one sample product, and the labelled reviews
```

[ARCHITECTURE.md](ARCHITECTURE.md) goes deeper.

Not connected with or endorsed by Amazon. The sample reviews are invented.
