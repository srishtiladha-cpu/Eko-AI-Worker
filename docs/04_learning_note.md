> **Out of date.** This file describes the 30 Nov 2026 version (one goal, one segment scheme). Version 2 (6 Dec 2026) changed the goal, personas, check-in paths and results: see README.md. To be rewritten.

# Learning note: why a tiny text classifier failed, and what that says about choosing a model

> **Draft for Srishti.** The facts and numbers below come from this build. Please rewrite it in your own
> voice and replace the bracketed parts with what you actually read, watched and tried.

## The concept

**Supervised text classification with very little data, and how well it generalises.** Specifically
naive Bayes over a bag of words, compared with hand-written rules and, as the next step, a zero-shot
large language model.

## What I read or watched

* [e.g. Jurafsky & Martin, *Speech and Language Processing*, chapter 4 "Naive Bayes and Sentiment Classification"]
* [e.g. a video or blog on precision, recall and F1]
* [e.g. Anthropic or OpenAI docs on zero-shot classification and prompt injection]

## What I attempted

I wanted the worker to read interview notes and tag the barriers each entrepreneur describes. I trained
naive Bayes on 100 labelled snippets (2 phrasings per barrier, plus light variations) and tested it on 30
simulated interviews written with **different** phrasings, about half in Hinglish, because that is what
real notes look like.

## What failed

| Approach | F1 |
|---|---|
| Keyword rules | 0.62 (precision 0.96, recall 0.46) |
| Naive Bayes | **0.19** |
| Rules + naive Bayes | 0.55 |

Naive Bayes learned *which words* appeared with each label, not *what the sentence meant*. "Udhaar maangne
mein sharam aati hai" and "people take things on credit and do not pay back" share no words, so the model
had nothing to go on. Worse, combining it with the rules added more wrong tags than right ones.

I also tried a character n-gram nearest-neighbour model, which should cope with spelling variation. It
did not beat the rules either, and I noticed I was tuning its threshold on the test set, which is leakage,
so I dropped it.

## What changed

1. **I stopped trying to make the model guess better and let the worker ask.** When it is not sure why
   someone is struggling, it asks one keypad question. In the simulation that lifted the goal metric from
   +4.2 to +5.4 pp, more than perfect understanding would add on top (+6.6 pp).
2. **I learned to pick the metric that matches the cost of being wrong.** A wrong barrier means a wrong
   suggestion to a real person, so I chose the high-precision approach and covered recall another way.
3. **I learned to separate training and test phrasings** and to be suspicious of good scores. My first
   rule list accidentally included words from the test interviews, so I rewrote it from the training
   phrasings only.
4. **Next:** run the same test with an LLM (the script is ready) and see whether it beats 0.46 recall at
   high precision, at a measured cost and latency.
