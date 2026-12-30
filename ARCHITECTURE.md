# Smokesignal: how it is built

The early warning is one file, `early.py`. It uses only the word rules in `agents/rules.py`. See
[ADR 003](docs/adr/003-two-reports-open-a-case.md). The rest of this page is about judging one product.

```
reviews.csv / .json ── check.py ─┐
                                 ├─> 1 triage ─> 2 patterns ─> 3 assessment ─> 4 action ─> result
product codes ─ app.py ─ Chrome ─┘    rules       Nova Micro    Claude Haiku     rules      email if HIGH
                                        │                            ▲                       or CRITICAL
                                        └────── safety floor ────────┘
```

## The pipeline (`agents/review_analyzer.py`)

| Stage | Function | Returns |
|:--|:--|:--|
| 1 | `run_triage_agent` | Counts per category, share of complaints, `severity`, `safety_incidents`, `safety_concerns`, `safety_floor`, `safety_quotes`, `unread_reviews` |
| 2 | `run_pattern_agent` | A list of themes, as text |
| 3 | `run_safety_agent` | `level`, `primary_concern`, observations, `reasoning`, `is_life_safety_risk`, `assessed_by` ("ai" or "rules") and `why_rules` |
| 4 | `run_action_agent` | `decision` and `actions_taken` |

`analyze_reviews_data()` runs all four on one product. The web server calls them one by one so that the page can show progress.

**Triage** reads each review with `agents/rules.py`. A match counts only on whole words, and only if no negation touches it. "It never overheated" does not count; "I can't believe it caught fire" does. Phrases about a silent alarm count only in a review about an alarm or detector. One- and two-star reviews with no known words still count as unhappy.

**The prompt for stage 2** holds up to 24,000 characters. Incidents go in first, then concerns and reviews in other languages, then other complaints, then the rest. If some are left out, the model is told how many.

**The safety floor** (`_apply_safety_floor`) is applied to every AI answer. If the AI says less than the floor, the level is raised and the reasoning begins "Raised from LOW to HIGH".

**Review text is untrusted.** The prompts say so, but the real protection is that instructions hidden in a review cannot lower the floor, and the model's answer can only choose one of four levels.

## The web server (`app.py`)

`POST /analyze` takes `{"asins": "...", "marketplace": "DE"}`; the marketplace may be a code or a domain. It answers with a stream of events: `start`, `progress`, `result` or `error` for each product, then `done` with the number that failed. If Chrome will not start, every product gets an `error`. At most 50 products per request.

It listens on 127.0.0.1 because it has no login and each request can spend money.

## Reading pages (`agents/review_fetcher.py`)

One headless Chrome opens up to ten tabs at a time and notes which product is in which tab. It reads up to 20 reviews from each product page. Ratings are understood in formats such as "4,5 von 5" and "5つ星のうち4.5". A review with no readable rating is left out of the average.

## Spending and results (`monitoring/`)

- **`token_tracker.py`** adds up what each call cost, using the token counts Bedrock returns and the prices in `config.py`. It checks the daily limit before every call and saves the day's spending in `.cache/`, so a restart does not reset it. After each call it publishes the totals to CloudWatch, which feeds the budget alarm.
- **`daily_cache.py`** keeps each result for the day, by product and marketplace. Files are written whole and then swapped in. The lock works within one server process.
- **`logger.py`** writes JSON logs to the program's output. Nothing sends them to CloudWatch; a log shipper has to. Without one, the error alarm has nothing to count.
- **`aws.py`** creates AWS clients on first use, so local mode and the tests need no AWS setup.

## When something fails

| What fails | What happens |
|:--|:--|
| Bedrock, or an unusable answer | The word rules answer; logged as an error; result marked and not kept |
| The daily budget is spent | The same, logged as a warning |
| The email cannot be sent | The result says so; the decision stands |
| CloudWatch | Ignored; the decision stands |
| A product page | An error for that product; the others carry on |
| No reviews | An error, never an approval |

## AWS (`infra/cloudformation.yaml`)

An SNS topic with one email address, a log group, three alarms (more than five products flagged in a day, more than three errors in five minutes, more than 80% of the budget), and a user that may only call the two models, publish to that topic and write this app's metrics. The template has not been deployed since these permissions were narrowed.
