# ADR 004: The AI reads, code decides

## Status

Accepted on 1 January 2027. Replaces the part of ADR 001 in which Claude Haiku sets the level.

## Context

The word rules know phrases. Harm told in other words passes them by. The AI was meant to catch that, but it was asked at the end:
it got a summary made by the word rules and quotes from the reviews they had already found.

On 40 real reports about cars, kept for practice, that showed in two ways ([the measurement](../ai-measurement.md)):

- **It missed harm.** When the rules had found nothing, the AI was told there was nothing. About a report of a crash it wrote
  that the product had no reviews.
- **It raised false alarms.** Nobody had told it that a dangerous fault and harm are different things here. So a fuel tank
  that leaked and hurt nobody became CRITICAL.

## Decision

1. **The AI reads each review by itself,** unless the word rules have already found harm in it. It isn't told what the rules think.
2. **It reports, it doesn't rate.** It names the worst harm in the review and says whether that harm happened, nearly
   happened, is feared or is denied.
3. **Code turns that into a level,** by the same rules as before: one review with harm is HIGH, two are CRITICAL, a dangerous
   fault is MEDIUM.
4. **The last AI step explains.** It may move the level only between two limits. It cannot go below what the reviews say happened.
   It cannot reach HIGH, where a person is emailed, without a review that describes harm or enough complaints.

## Consequences

**Good**

- Every alert can be traced to a review that a person can read.
- The AI gets a question with a checkable answer, so it can be measured.
- If the AI fails, the word rules work as they did before.

**Bad**

- One more AI call for each review. With Nova Micro that is about $0.00003, with the free AI on a laptop about 15 seconds.
- An AI that senses danger across many reviews, none of which reports harm, can no longer raise the alarm by itself.
- A review can contain instructions that talk the AI out of harm only the AI would have seen in it. It can't affect other reviews.

## Alternatives considered

- **More word rules.** They would have to be written for each kind of product, and words for a crash, a fall or a burn never end.
- **Only a better prompt for the last step.** It would still not see the reviews that the rules had passed over.
