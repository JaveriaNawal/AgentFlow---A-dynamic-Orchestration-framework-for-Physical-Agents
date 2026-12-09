# Planner test results

Run on 09 Dec 2026 14:34 with planner model gemini/gemini-3.5-flash-lite. Made by `python -m scripts.planner_test`.

## Summary

| Measure | Value |
|---|---|
| runs | 10 |
| passed | 6/10 |
| plan ok | 10/10 |
| tasks ok | 10/10 |
| agents ok | 10/10 |
| parallel ok | 0/0 |
| answer ok | 6/10 |
| average latency (s) | 7.3 |
| median latency (s) | 6.8 |
| average tokens | 3255 |

## Each run

| # | Request | Tasks | Agents used | Plan | Agents | Parallel | Answer | Passed | Time (s) | Tokens |
|---|---|---|---|---|---|---|---|---|---|---|
| 3.1 | What do 3 chicken biryanis and 2 kheers cost in total? | 3 | General Assistant, Waiter | yes | yes | - | yes | yes | 10.6 | 3658 |
| 3.2 | What do 3 chicken biryanis and 2 kheers cost in total? | 3 | General Assistant, Waiter | yes | yes | - | yes | yes | 6.5 | 3598 |
| 3.3 | What do 3 chicken biryanis and 2 kheers cost in total? | 3 | General Assistant, Waiter | yes | yes | - | yes | yes | 7.8 | 3633 |
| 3.4 | What do 3 chicken biryanis and 2 kheers cost in total? | 3 | General Assistant, Waiter | yes | yes | - | yes | yes | 6.8 | 3666 |
| 3.5 | What do 3 chicken biryanis and 2 kheers cost in total? | 3 | General Assistant, Waiter | yes | yes | - | yes | yes | 6.5 | 3658 |
| 9.1 | How many people do 2 chicken karahis serve, and what do they cost together? | 2 | General Assistant, Waiter | yes | yes | - | NO | NO | 6.8 | 2887 |
| 9.2 | How many people do 2 chicken karahis serve, and what do they cost together? | 2 | General Assistant, Waiter | yes | yes | - | NO | NO | 7.2 | 2849 |
| 9.3 | How many people do 2 chicken karahis serve, and what do they cost together? | 2 | General Assistant, Waiter | yes | yes | - | NO | NO | 7.1 | 2951 |
| 9.4 | How many people do 2 chicken karahis serve, and what do they cost together? | 2 | General Assistant, Waiter | yes | yes | - | NO | NO | 6.8 | 2804 |
| 9.5 | How many people do 2 chicken karahis serve, and what do they cost together? | 2 | General Assistant, Waiter | yes | yes | - | yes | yes | 6.7 | 2843 |

## Problems

- 9.1: answer does not contain [('4 people', 'four people', 'serve 4', 'serves 4', 'serve: 4', 'serves: 4', 'people: 4', 'servings: 4', '4 persons'), '3600']. Answer: 2 chicken karahis serve 4 people. 2 chicken karahis cost PKR 7200 together.
- 9.2: answer does not contain [('4 people', 'four people', 'serve 4', 'serves 4', 'serve: 4', 'serves: 4', 'people: 4', 'servings: 4', '4 persons'), '3600']. Answer: 2 chicken karahis serve 4 people. 2 chicken karahis cost PKR 7200 together.
- 9.3: answer does not contain [('4 people', 'four people', 'serve 4', 'serves 4', 'serve: 4', 'serves: 4', 'people: 4', 'servings: 4', '4 persons'), '3600']. Answer: 2 chicken karahis serve 4 people. 2 chicken karahis cost PKR 7200.
- 9.4: answer does not contain [('4 people', 'four people', 'serve 4', 'serves 4', 'serve: 4', 'serves: 4', 'people: 4', 'servings: 4', '4 persons'), '3600']. Answer: 2 chicken karahis serve 4 people and cost PKR 3604 together.
