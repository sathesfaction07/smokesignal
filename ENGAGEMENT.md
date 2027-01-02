# Engagement readout: Smokesignal

How this project would be scoped, delivered and handed over if it were a customer engagement.
The customer is a composite: a product safety team at a large online retailer, not a named
company. Test results are reproducible from this repository; costs are estimates from list prices.

## The customer and what they asked for

Customer reviews arrive continuously across thousands of products. A few mention fires, choking
hazards or injuries, often in passing and often in reviews with four or five stars. The team finds
them late, by chance or after a complaint escalates.

**The ask:** "Use an LLM to read all the reviews and tell us which products are dangerous."

## What discovery found

| Observed | What it meant |
|:--|:--|
| Most reviews contain no complaint at all | A free keyword pass finds the obvious reports first. A very cheap model then reads the rest one by one, because people describe harm in words no list contains |
| Grouping complaints into themes is mechanical; judging severity is not | Two models: a very cheap one for grouping, a stronger one for the risk call |
| "Flag for removal" is a policy decision with legal weight | The final action must come from versioned rules on the model's risk level, not from the model |
| The team's spend is approved monthly | A hard daily budget, checked before every model call, with a deterministic fallback when it is reached |
| One report of a fire outweighs a hundred happy reviews | Rules set the lowest level a product may get. No model can lower it, and none can alert anybody without a review that describes harm or enough complaints |
| Alert fatigue already exists | Email only for HIGH and CRITICAL; everything else goes to metrics |

## What was delivered

- A four-stage pipeline: triage (word rules, then Amazon Nova Micro reads each review in which they
  found no harm), theme grouping (Amazon Nova Micro), risk assessment (Claude Haiku), and a
  rule-based action decision.
- A deterministic fallback for each model stage, used on any failure or when the budget is spent.
  It leans towards caution, and the result says that rules, not the model, gave the answer.
- A safety floor: one review in which the rules or the model find harm is enough to alert a person.
- Per-model token and cost tracking with a daily cap, a same-day cache keyed by product and
  marketplace, and alerts through SNS with CloudWatch metrics and alarms.
- Infrastructure as code (CloudFormation) with an IAM user that may only do what the app needs.
- A web page that shows each product's result as its stages complete, and a command that checks a
  file of reviews with no AWS account.

## Proof that it works

| Claim | Evidence | Reproduce |
|:--|:--|:--|
| Triage catches complaints across five categories | Keyword and rule tests | `pytest tests/unit/test_keyword_triage.py tests/unit/test_rules.py` |
| On 120 real reports about cars, a free model passed on 52 of 60 with harm and raised 6 false alarms in 60. Word rules alone: 19 and 4 | [Measurement](docs/ai-measurement.md), pass marks set beforehand, reached at the second attempt | `python scripts/measure_ai.py score test-2` |
| One serious report that the rules find reaches a person, whatever the model says | Safety floor tests | `pytest tests/unit/test_safety_floor.py` |
| The word rules read 36 kept-back labelled reviews as labelled. The reviews are invented, by the author of the rules | Labelled reviews | `python evaluate.py held_back` |
| Actions follow the policy exactly at every boundary | Action decision tests | `pytest tests/unit/test_action_decision.py` |
| A model outage or a spent budget degrades safely, never errors | Fallback tests | `pytest tests/unit/test_fallbacks.py` |
| Spending stops at the cap, give or take one call, and a restart does not reset it | Token tracker tests | `pytest tests/unit/test_token_tracker.py tests/unit/test_budget_and_cache_files.py` |
| The stages work together | Pipeline test with Bedrock, SNS and CloudWatch mocked | `pytest tests/integration/test_pipeline.py` |

## What is not yet proven, and how the engagement would prove it

**The paid models have not been measured, and neither have shop reviews.** The measurement used a free
model on a laptop and owners' reports about cars. It shows that the method works, not whether Nova and
Haiku rate a real product's risk correctly. Phase 1 is built around closing that gap: products the safety team has already investigated become a
labelled set, and the readout reports how many confirmed hazards Smokesignal flagged (recall, the
number that matters) and how many flags were noise (the number that matters to the team's time),
for the model path and for the fallback path separately.

**Review collection is a demonstration.** The browser-based fetcher is fragile by nature. In a
real deployment the customer's own review data feed replaces it, and that integration is the
first piece of work in phase 1.

## Rollout plan

| Phase | What changes | Gate to move on |
|:--|:--|:--|
| 1. Shadow | Connect the customer's review feed; run daily; no alerts sent; compare flags with the team's own investigations | Recall on known hazards measured and agreed; noise rate acceptable to the team |
| 2. Alert | HIGH and CRITICAL alerts go to the safety team's queue for review | Every alert is triaged within the team's SLA; false alarms reviewed weekly and fed into keywords and prompts |
| 3. Scale | Extend to all products and to non-English marketplaces | Word rules cover the new languages, checked by native speakers |

## Risks and open items

- **The word rules are mostly English.** Reviews they cannot read are counted and shown, and the
  model reads them one by one, but how well it does in other languages has not been measured.
- **Tested with tens of products, not thousands.** Throughput and cache behaviour at scale are
  unverified.
- **Costs** (~$0.004 per product) are list-price estimates, not measured spend.

## Feedback for the platform team

Every model call here needed the same scaffolding around it: a budget check, token accounting, a
deterministic fallback and a cache. Customers rebuild this in each project; a managed per-project
spend cap with a fallback hook would remove a week of work from most engagements like this one.
