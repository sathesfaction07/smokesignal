# Measuring the AI on real reports

**In short:** on 120 real reports about cars that it had never seen, the AI passed on 52 of the 60 with harm and raised 6 false alarms in the
60 without. That reaches all three marks set beforehand. It took two rounds: the first repair raised 18 false alarms and failed.
[The final result](#second-round-the-results) is at the end of the page.

**The question.** Smokesignal's AI judges how dangerous a product is. Nobody had measured that judgement. It was built for a
paid service, and it never reads the customers' words in full: it sees a summary made by the word rules. Does it help?

**The reports.** People in the United States report faults in their cars to the road safety agency, NHTSA. Each report has the
owner's own words, and boxes for "crash", "fire" and the number of people injured or killed. That makes it possible to check
what a program understood from the words alone. An owner's report is not a confirmed fault.

## The cars

Written on 1 January 2027, before any report about them was downloaded.

- 40 car models: four each from ten makers that sell a lot in the United States. All of model year 2015, so there has been time
  for reports and recalls. The list is in [`scripts/get_nhtsa.py`](../scripts/get_nhtsa.py).
- I picked them from general knowledge, as familiar names, without looking at NHTSA's figures. I knew beforehand that some of
  them, such as the Jeep Cherokee, have had well-known recalls.
- If NHTSA has no reports under a name, the maker's reserve model takes its place.
- **Practice or test:** one model of each maker is for practice, the other three for the test. Chance decides: the model whose
  name has the lowest SHA-256 value is the practice one.
- The download stops at 50 MB. It takes one model of each maker in turn, so a stop would not leave out whole makers.
- The reports themselves stay out of this repository, and the vehicle numbers (VIN) are dropped before anything is saved. What
  is published: report numbers, labels and results.

**What came back:** 23 MB about 40 cars, listed in
[results/nhtsa-download.json](../results/nhtsa-download.json). NHTSA has no reports under "F-150", so the Ford Focus took its place.

## The plan

Written on 1 January 2027, before any AI had read a report. I had read reports about the practice cars only.

**What is tested.** Smokesignal emails a person when it judges something HIGH or CRITICAL. Its own rule is that one report of a
fire or an injury is enough, and a mere worry is not, because people stop reading alerts that come for everything. So each
report goes through the whole program by itself, and the question is: does a person get the email?

**The reports.** 120 for the test: from each of the 30 test cars, chance picks 2 with harm and 2 without. *Harm* means the
owner ticked crash or fire, or gave a number of injured or dead. 40 for practice, picked the same way from the 10 practice cars.
Repeated texts and texts under 20 characters are left out. The report numbers are in
[results/ai-sample.json](../results/ai-sample.json), and anybody can look them up at NHTSA.

**What is compared**

- *Word rules alone,* as in the free mode.
- *Today's AI step:* the AI gets a summary made by the word rules, a list of themes, and quotes from the reviews the rules found.
- *A repaired AI step,* worked out on the practice cars only and committed before the test. My guess at the fault: what the rules
  miss, the AI hardly sees, and nobody tells it what deserves an email.

**The model.** `qwen3:8b` in [Ollama](https://ollama.com), free, on a laptop without a graphics card. It does the work of both
paid models. This says nothing about the paid ones, which stay unmeasured.

**The repair,** settled on practice reports only ([ADR 004](adr/004-the-ai-reads-code-decides.md)). The AI now reads each report
itself, unless the word rules have already found harm in it, and says whether harm happened. Code sets the level. It took three
versions of the instructions. On the 40 practice reports:

| | Harm that reached a person | No harm, but a person was alerted |
|:--|--:|--:|
| Word rules alone | 8 of 20 | 0 of 20 |
| Today's AI step | 15 of 20 | 8 of 20 |
| Repaired, first instructions | 19 of 20 | 3 of 20 |
| Repaired, second | 19 of 20 | 3 of 20 |
| Repaired, third and final | 20 of 20 | 1 of 20 |

These numbers flatter the repair, because it was made with these reports. In the test, the two later steps of the repaired program are
left out to save time. For a single report they cannot change whether a person is alerted, and a test proves it
(`tests/unit/test_reader.py`).

**Pass marks** for the repaired step, out of 60 reports with harm and 60 without:

1. At least 51 of the 60 with harm reach a person.
2. At most 9 of the 60 without harm do.
3. More of the 120 are right than with the word rules alone, and more than with today's AI step.

One run each. Published either way, and nothing is changed after seeing a test score.

**The boxes are not perfect.** On the practice cars some owners tick "crash" and never mention one, and others describe smoke
and tick nothing. That is why the marks are not 60 and 0. As a second opinion, an AI assistant (Claude, which also wrote the
repair) reads the 120 texts after the repair is final and before the test, without seeing the boxes, and notes whether the
words themselves say that somebody was hurt, or that there was a crash, a fire, smoke or a burning smell. Both counts are published. The pass marks use the boxes.

**Limits known beforehand.** The word rules were written for things sold in a shop, not for cars, and do not know the word
"crash". The program normally judges many reviews together, here one at a time. These are complaints, so there are no happy
customers among them. It is one small model.

## Results

One run each on 1 January 2027, on 120 reports that nothing had been tried on before. **The repaired step misses a pass mark:
it raises too many false alarms.**

| | Harm that reached a person | No harm, but a person was alerted | Right, of 120 |
|:--|--:|--:|--:|
| Word rules alone | 23 of 60 | 1 of 60 | 82 |
| Today's AI step | 44 of 60 | 38 of 60 | 66 |
| Repaired AI step | **57 of 60** | **18 of 60** | **99** |

| Pass mark | Result | |
|:--|--:|:--|
| 1. At least 51 of the 60 with harm reach a person | 57 | reached |
| 2. At most 9 of the 60 without harm do | 18 | **missed** |
| 3. More right than the word rules (82) and than today's AI step (66) | 99 | reached |

- **Today's AI step did worse than having no AI.** It alerted a person for 38 of the 60 reports without harm.
- **The repair finds far more real harm than the word rules,** 57 against 23. The price is 18 false alarms against 1.
- **The second opinion says the same.** Going by the words alone, 57 of the 120 reports describe harm. The repaired step passed on 56
  of these, and 19 of the other 63. The boxes and the second opinion agree on 115 of the 120.
- **The practice numbers did flatter the repair:** 1 false alarm in 20 there, 18 in 60 here.

**What the false alarms have in common,** read after the scores were known. Most are breakdowns without a crash, a fire or an injury: an
engine that lost its oil, a car that stalled on the motorway. The step is meant to keep "this could have hurt somebody" apart
from "this hurt somebody", and for serious breakdowns it fails to. One of the 18 does describe smoke under the bonnet, with no box
ticked. Of the 3 missed reports, two never mention harm in their words, and one is a real miss: airbags that stayed shut in a
crash at 50 miles an hour.

Nothing was changed after seeing these scores. The next repair is tested on other reports.

## Second round: the plan

Written on 1 January 2027, after the first results and before the AI had read any of the new test reports.

**The repair.** When the AI claims that harm happened, it now gets a second question: which of these things took place? The list also
holds harmless answers, such as "it stopped, stalled or lost power" and "a part broke". In the first round the AI's own
summaries were right ("engine stopped on freeway, requiring towing"), but every answer it could give next was a kind of harm, and it
chose "crash". I worked the question out on reports whose scores were already known.

It took two steps. The first list of answers kept 33 of the 34 reports with harm in which the AI had claimed harm, and dropped 11 of
17 without. On the 60 new practice reports it found 19 of 20 with harm, and raised 6 false alarms in 40. That is too close to the
limit, so I made the list more exact before using the test reports: what it hit, and a harmless twin for each kind of harm, such as
"a safety device failed, or went off, with no collision and no fire". Of all 71 known claims, the final list keeps 41 of 43 with harm and
drops 24 of 28 without. Yes-or-no questions, a third question for the customer's own words, and letting the model think first
(over four minutes for each report on this laptop) were tried too, and were no better or too slow.

**New reports,** drawn by chance from the same download, none of them used before
([results/ai-sample-2.json](../results/ai-sample-2.json)):

- 60 for practice, from the 10 practice cars: 20 with harm and 40 without.
- 120 for the test, from the 30 test cars: 60 with harm and 60 without. One car had a single unused report with harm, so another car
  gives one more.

**The rest stays as it was:** the same model, the same comparison, the same three pass marks (at least 51 of 60, at most 9 of 60, more
right than the word rules and than the AI step from before the repairs), one run each. The blind second opinion is given before the run
again. Published either way.

## Second round: the results

One run each on 1 and 2 January 2027. **The repaired step reaches all three pass marks.**

| | Harm that reached a person | No harm, but a person was alerted | Right, of 120 |
|:--|--:|--:|--:|
| Word rules alone | 19 of 60 | 4 of 60 | 75 |
| AI step before the repairs | 44 of 60 | 29 of 60 | 75 |
| Repaired AI step | **52 of 60** | **6 of 60** | **106** |

| Pass mark | Result | |
|:--|--:|:--|
| 1. At least 51 of the 60 with harm reach a person | 52 | reached, by one |
| 2. At most 9 of the 60 without harm do | 6 | reached |
| 3. More right than the word rules (75) and than the AI step before the repairs (75) | 106 | reached |

- **The gain over both others is far more than luck.** Of the 120 reports, 33 were right only with the repaired step and 2 only with the
  word rules. Against the AI step before the repairs it is 35 and 4.
- **It still misses real harm:** 8 of the 60. In 6 of these the AI had first said that harm happened, and the second question talked it
  out of that. One was a car wreck in which the airbags stayed shut. That is the price of fewer false alarms.
- **Most false alarms now come from the word rules,** 4 of the 6. They react to words such as "overheated", and to a fire that a recall notice
  only warns of.
- **The second opinion agrees in general.** Going by the words alone, 57 of the 120 describe harm. The repaired step passed on 50 of them, and 8
  of the other 63. The boxes and the second opinion agree on 115 of the 120.
- **With 60 reports in each group the true shares are uncertain.** On other reports like these, somewhere between 76% and 93% of those with harm
  would reach a person, and between 5% and 20% of those without.
- **Two answers took almost an hour,** probably because the laptop went to sleep, and were given up: one of the repaired step, one of the step
  before it. As in normal use, the word rules answered instead. Both reports are without harm and were counted right. If both had been
  false alarms, every mark would still be reached.

**What this doesn't show.** How the paid models do. How it does on shop reviews, which are shorter and mostly happy. Whether it is
good enough for a safety team, who would have to set that mark themselves.

## A question that was dropped

Would Smokesignal have raised the alarm on cars that were recalled later, and stayed calm on the others? The counts alone say
that this cannot be tested fairly here. Nearly every car has some recall, so I counted only those where the recall names a fire
risk and came in 2017 or later: 13 of the 30 test cars. But

- 4,482 reports came in before those recalls. At about 20 seconds each, the model would need a full day for these 13 cars alone,
  and more for the 17 to compare with;
- the cars without such a recall have reports of fires too, 48 for the Hyundai Sonata. To call that many or few, one would have
  to know how many of each car are on the road, and NHTSA's reports don't say;
- with 13 cars against 17, one car more or less changes the result by 6 to 8 points.
