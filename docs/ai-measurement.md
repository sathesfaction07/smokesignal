# Measuring the AI on real reports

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
