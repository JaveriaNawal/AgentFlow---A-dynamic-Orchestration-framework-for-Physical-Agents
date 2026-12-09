# Planner test results

Run on 09 Dec 2026 14:40 with planner model gemini/gemini-3.5-flash-lite. Made by `python -m scripts.planner_test`.

## Summary

| Measure | Value |
|---|---|
| runs | 30 |
| passed | 28/30 |
| plan ok | 29/30 |
| tasks ok | 29/30 |
| agents ok | 29/30 |
| parallel ok | 6/6 |
| answer ok | 28/30 |
| average latency (s) | 4.6 |
| median latency (s) | 3.6 |
| average tokens | 1622 |

## Each run

| # | Request | Tasks | Agents used | Plan | Agents | Parallel | Answer | Passed | Time (s) | Tokens |
|---|---|---|---|---|---|---|---|---|---|---|
| 1.1 | What is 17 * 23? | 1 | General Assistant | yes | yes | - | yes | yes | 4.5 | 1196 |
| 1.2 | What is 17 * 23? | 1 | General Assistant | yes | yes | - | yes | yes | 3.2 | 1196 |
| 1.3 | What is 17 * 23? | 1 | General Assistant | yes | yes | - | yes | yes | 2.9 | 1174 |
| 2.1 | What is the price of chicken karahi? | 1 | Waiter | yes | yes | - | yes | yes | 3.4 | 1124 |
| 2.2 | What is the price of chicken karahi? | 1 | Waiter | yes | yes | - | yes | yes | 3.5 | 1143 |
| 2.3 | What is the price of chicken karahi? | 1 | Waiter | yes | yes | - | yes | yes | 4.0 | 1143 |
| 3.1 | What do 3 chicken biryanis and 2 kheers cost in total? | 3 | General Assistant, Waiter | yes | yes | - | NO | NO | 7.7 | 3658 |
| 3.2 | What do 3 chicken biryanis and 2 kheers cost in total? | 3 | General Assistant, Waiter | yes | yes | - | yes | yes | 8.5 | 3667 |
| 3.3 | What do 3 chicken biryanis and 2 kheers cost in total? | 3 | General Assistant, Waiter | yes | yes | - | yes | yes | 8.5 | 3718 |
| 4.1 | How much does a pizza cost on the menu? | 1 | Waiter | yes | yes | - | yes | yes | 3.3 | 1130 |
| 4.2 | How much does a pizza cost on the menu? | 1 | Waiter | yes | yes | - | yes | yes | 3.6 | 1130 |
| 4.3 | How much does a pizza cost on the menu? | 1 | Waiter | yes | yes | - | yes | yes | 3.1 | 1129 |
| 5.1 | How many words are in this sentence: AgentFlow plans tasks and gives them to the best agent | 1 | General Assistant | yes | yes | - | yes | yes | 2.8 | 1276 |
| 5.2 | How many words are in this sentence: AgentFlow plans tasks and gives them to the best agent | 1 | General Assistant | yes | yes | - | yes | yes | 3.3 | 1279 |
| 5.3 | How many words are in this sentence: AgentFlow plans tasks and gives them to the best agent | 1 | General Assistant | yes | yes | - | yes | yes | 3.0 | 1279 |
| 6.1 | Review this Python code and suggest a fix: def add(a, b): return a - b | 1 | Code Reviewer | yes | yes | - | yes | yes | 3.3 | 776 |
| 6.2 | Review this Python code and suggest a fix: def add(a, b): return a - b | 1 | Code Reviewer | yes | yes | - | yes | yes | 2.7 | 766 |
| 6.3 | Review this Python code and suggest a fix: def add(a, b): return a - b | 1 | Code Reviewer | yes | yes | - | yes | yes | 3.0 | 826 |
| 7.1 | Is daal chawal spicy, and how much does it cost? | 1 | Waiter | yes | yes | - | yes | yes | 3.4 | 1156 |
| 7.2 | Is daal chawal spicy, and how much does it cost? | 1 | Waiter | yes | yes | - | yes | yes | 4.9 | 1178 |
| 7.3 | Is daal chawal spicy, and how much does it cost? | 1 | Waiter | yes | yes | - | yes | yes | 3.3 | 1187 |
| 8.1 | What is the price of kheer? Separately, what is 144 divided by 12? | 2 | General Assistant, Waiter | yes | yes | yes | yes | yes | 5.9 | 2111 |
| 8.2 | What is the price of kheer? Separately, what is 144 divided by 12? | 2 | General Assistant, Waiter | yes | yes | yes | yes | yes | 4.6 | 2113 |
| 8.3 | What is the price of kheer? Separately, what is 144 divided by 12? | 2 | General Assistant, Waiter | yes | yes | yes | yes | yes | 5.3 | 2111 |
| 9.1 | How many people do 2 chicken karahis serve, and what do they cost together? | 2 | General Assistant, Waiter | yes | yes | - | yes | yes | 6.9 | 2699 |
| 9.2 | How many people do 2 chicken karahis serve, and what do they cost together? | 1 | General Assistant | NO | NO | - | NO | NO | 3.4 | 705 |
| 9.3 | How many people do 2 chicken karahis serve, and what do they cost together? | 2 | General Assistant, Waiter | yes | yes | - | yes | yes | 8.3 | 2587 |
| 10.1 | Review this code: for i in range(10): print(i). Also, what is 2 to the power of 10? | 2 | Code Reviewer, General Assistant | yes | yes | yes | yes | yes | 4.6 | 1813 |
| 10.2 | Review this code: for i in range(10): print(i). Also, what is 2 to the power of 10? | 2 | Code Reviewer, General Assistant | yes | yes | yes | yes | yes | 6.8 | 1517 |
| 10.3 | Review this code: for i in range(10): print(i). Also, what is 2 to the power of 10? | 2 | Code Reviewer, General Assistant | yes | yes | yes | yes | yes | 4.9 | 1887 |

## Problems

- 3.1: answer does not contain ['2550']. Answer: 3 times the price of chicken biryani: 1950 PKR 2 times the price of kheer: 600 PKR Total cost: 1250 PKR
- 9.2: planner fallback: Planner model failed: HTTPStatusError: Server error '503 Service Unavailable' for url 'https://generativelanguage.googleapis.com/v1beta/openai/chat/completions'
For more information check: https://developer.mozilla.org/en-US/docs/Web/HTTP/Status/503; 1 tasks, expected 2 to 3; missing agents: Waiter; answer does not contain [('4 people', 'four people', 'serve 4', 'serves 4', 'serve: 4', 'serves: 4', 'people: 4', 'servings: 4', '4 persons'), '3600']. Answer: According to the recipe, 2 chicken karahis serve 4-6 people.   To calculate the cost, I need more information about the price of the ingredients.
