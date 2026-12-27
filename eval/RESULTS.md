# Test details

Two tests, each on 15 articles from December 2026 that the reader had never been run on. Recall is the share of expected facts it found. Precision is the share of the facts it added that are right.

| | First test | Second test |
| --- | --- | --- |
| Recall | 43 of 69 (62%) | 30 of 52 (58%) |
| Precision | 86 of 101 (85%) | 80 of 98 (82%) |

- The second test ran on the version published here, with labels [published before the run](gold_dec26.json). Four small fixes came after it and are not measured.
- Claude drafted the labels from the article text and also judged the facts that had no label. No person has checked either yet.
- In the first test, described groups such as "Chinese AI firms" were counted as valid after scoring. Without them, 77 of 101 are right.
- In the second test one article failed completely, and its 3 facts count as missed. Two articles had been edited slightly on their sites after labelling.
- Events and sectors are not scored.
- The model is gpt-oss-20b. On five articles it beat Gemma 4 E4B and Qwen 3.5 9B.
- The first 39 articles were read in a free Colab session. The first run on GitHub with Groq, on 27 December 2026, read 15 more: 11 worked and added 72 facts, 4 failed on invalid JSON. Those facts have not been scored.
