# Evidence Engine

Type a research question or a claim. Get a short answer made only from the abstracts of published papers, with the exact sentence from each paper it rests on.

**Status: a design. Nothing runs yet.** Read [the design](docs/DESIGN.md) and [the decisions behind it](docs/DECISIONS.md).

## The idea
A language model writes convincing sentences whether or not a source supports them. So in this design the model never has the last word:

- **Ordinary code checks every quote.** A quote that isn't in the paper's abstract, word for word, is dropped. A sentence without a checked quote is dropped too.
- **A claim gets a label:** *Supported*, *Contradicted*, *Papers disagree* or *Not enough evidence*. Code computes it from the checked quotes. The model doesn't choose it.
- **Retracted papers stand apart** and never count as evidence.
- **No papers, no answer.** If the search fails, the model doesn't fill the gap from what it learned in training.

The label describes the papers that were found. It doesn't say what is true, and it isn't medical advice.

## Data
- **Papers:** [OpenAlex](https://openalex.org) (CC0), searched at the moment of the question. Abstracts only, no full texts.
- **Tests:** 40 cases of our own, and 100 pairs of a claim and an abstract, labelled by experts, from [SciFact](https://github.com/allenai/scifact).

## License
[MIT](LICENSE)
