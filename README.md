# prompt-rubric-scorer

I score AI model answers against written rubrics in my AI training
work, in English and in Tamil. Two things kept bothering me. A single
average hides where a model is actually weak. And two raters can look
like they agree just because most answers are decent.

So I built this. It takes a rubric, a set of prompt and response
pairs, and scores from two or more raters. It reports weighted scores
by model, by language and by criterion, a head to head on shared
prompts, and proper agreement statistics between raters. Standard
library only, no dependencies.

The sample data is made up. Twelve prompts, six English and six
Tamil, each answered by model-a and model-b, scored by two raters.
The prompts, responses and scores were written for this repo. They
are not output from any real model and not from any client project.

## How it works

Three files in, reports out:

- `data/rubric.json`: the criteria. The sample rubric has accuracy
  (weight 3), completeness (2), tone (1) and Tamil fluency (2), each
  scored 1 to 5 with written anchors for what each score means.
- `data/sample_items.json`: one entry per response, with the prompt,
  the response, the model, the language and a topic. Responses to
  the same prompt share a `prompt_id`, which is what makes the head
  to head possible.
- `data/sample_scores.csv`: one row per rater, item and criterion,
  with an optional note. A score of `NA` means not applicable.

Two design choices matter:

- **NA rescales, it does not punish.** Tamil fluency does not apply
  to an English answer. Marking it NA drops the criterion and
  rescales the other weights, instead of counting it as zero. An
  English answer with accuracy 5 and tone 1 scores 75, not 50.
- **Each item counts once.** Group averages use the mean across an
  item's raters first, then average items. Averaging raw scores
  would let an item with more raters outweigh the rest.

Agreement is reported four ways, because each one catches something
the others miss: exact agreement, agreement within one point, mean
gap with a bias figure (does one rater score lower on average?), and
Cohen's kappa, both plain and quadratic weighted. Percent agreement
flatters everyone when most answers are good. Kappa corrects for the
agreement you would expect by chance. The weighted version also
treats a 4 against a 5 as a near miss and a 2 against a 5 as a real
split, which is how rubric scores actually behave. On an ordered
scale, weighted kappa is the number to trust.

## Run it

```bash
python3 -m prompt_rubric_scorer validate
python3 -m prompt_rubric_scorer rubric
python3 -m prompt_rubric_scorer score
python3 -m prompt_rubric_scorer score --format md
python3 -m prompt_rubric_scorer score --pass-mark 80 --format csv
python3 -m prompt_rubric_scorer agreement
python3 -m prompt_rubric_scorer agreement --raters rater-1 rater-2 --format json
python3 -m prompt_rubric_scorer disagreements --threshold 2
python3 -m prompt_rubric_scorer template --kind scores
python3 scripts/demo.py
python3 -m unittest discover -s tests
```

Point `--rubric`, `--items` and `--scores` at your own files to use
it on real work. Output formats: text, Markdown, CSV and JSON where
they make sense.

Exit codes: 0 fine, 1 a check failed (an item under the pass mark on
`score`, weighted kappa under `--min-kappa`, default 0.6, on
`agreement`; `--no-fail` turns both off), 2 bad input. Validation
collects every problem it can find, with line numbers for the CSV,
instead of stopping at the first one.

## What the sample says

Model-a wins, and it is not close: 81.5 against 56.8, 10 wins, 1
loss and 1 tie on the 12 shared prompts, mean margin 24.7 points.
92% of model-a answers clear the 70 pass mark. Only 25% of model-b
answers do.

But the criterion split is the interesting part. Model-a is accurate
(4.62) and complete (4.29) but stiff: tone 3.50, Tamil fluency
3.67. Model-b is the opposite. Tone 4.25 and Tamil fluency 4.25,
but accuracy 2.96. It sounds like a person and gets the GST sum
wrong, tells a supervisor to have a friendly word instead of
stopping unsafe work, and reassures a fever patient without naming
any warning signs. Smooth and wrong is the dangerous combination,
and a single average would have hidden why.

The one prompt model-b wins outright is the Tamil fractions
explanation for a child, where warmth and simple words carry it. The
tie is the water saving answer. Model-b's best Tamil is genuinely
good. It just cannot be trusted with a figure or a safety call.

The raters agree well where the rubric is concrete and badly where
it is not. Overall weighted kappa is 0.736 across 84 pairs, exact
agreement 63%, within one point 98%. Accuracy is the strongest
criterion at 0.894. Tone is the weakest at 0.411, exact agreement
only 50%, and both disagreements of 2 points or more in the whole
sample are tone: a vague delay letter one rater called corporate and
the other forgave, and a leave letter one rater called too casual
for a manager. That is a rubric problem, not a rater problem. The
tone anchors need examples, not more training.

Bias tells its own story. Rater-2 scores Tamil fluency 0.42 points
lower on average than rater-1, the biggest bias of any criterion,
while scoring tone 0.33 higher. One rater is stricter about
language and softer about register. Worth knowing before you average
them and move on.

Full outputs are in `examples/`: the score report in Markdown, the
agreement table, the disagreement list, item scores as CSV, and the
rubric with its anchors.

## Honest limits

This tool adds up scores. It does not judge answers. A human still
has to read each response and score it, and the quality of everything
here depends on the rubric anchors and the raters using them.

Kappa has known quirks. When almost every score lands in one or two
categories, kappa can look low even when raters agree often, which
is why exact and within-one agreement are printed next to it. If
both raters give every item the identical score, kappa is undefined
and the tool says so instead of printing a flattering 1.0. The word
labels (moderate, substantial, and so on) are the usual Landis and
Koch bands. They are a rough guide people quote, not a law.

The sample is small, 12 prompts, and I wrote both the responses and
the scores, so the model gap says nothing about any real model. It
shows the shape of the reports, nothing more. With real data I would
want far more prompts before trusting a 24.7 point margin, and I
would check whether the tone anchors fixed the agreement before
blaming either rater.

## Tests

36 tests, standard library `unittest`, pytest compatible. They cover
weight rescaling on NA, item and group averaging, head to head on
shared prompts only, kappa against a known textbook value, weighted
kappa rewarding near misses, the undefined kappa case, validation
collecting all problems at once, exit codes, and every output
format. The sample numbers in this README are asserted in the test
suite, so they cannot drift from the code.
