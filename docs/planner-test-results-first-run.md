# Planner test results

Run on 08 Dec 2026 18:00 with planner model gemini/gemini-3.5-flash-lite. Made by `python -m scripts.planner_test`.

## Summary

| Measure | Value |
|---|---|
| runs | 30 |
| passed | 10/30 |
| plan ok | 13/30 |
| tasks ok | 24/30 |
| agents ok | 16/30 |
| parallel ok | 4/6 |
| answer ok | 15/30 |
| average latency (s) | 15.3 |
| median latency (s) | 7.8 |
| average tokens | 1003 |

## Each run

| # | Request | Tasks | Agents used | Plan | Agents | Parallel | Answer | Passed | Time (s) | Tokens |
|---|---|---|---|---|---|---|---|---|---|---|
| 1.1 | What is 17 * 23? | 1 | General Assistant | yes | yes | - | yes | yes | 3.6 | 1056 |
| 1.2 | What is 17 * 23? | 1 | General Assistant | yes | yes | - | yes | yes | 3.0 | 1022 |
| 1.3 | What is 17 * 23? | 1 | General Assistant | NO | yes | - | yes | NO | 2.8 | 612 |
| 2.1 | What is the price of chicken karahi? | 1 | General Assistant | NO | NO | - | NO | NO | 62.4 | 653 |
| 2.2 | What is the price of chicken karahi? | 1 | General Assistant | NO | NO | - | NO | NO | 6.7 | 624 |
| 2.3 | What is the price of chicken karahi? | 1 | General Assistant | NO | NO | - | NO | NO | 7.2 | 652 |
| 3.1 | What do 3 chicken biryanis and 2 kheers cost in total? | 1 | General Assistant | NO | NO | - | NO | NO | 3.9 | 668 |
| 3.2 | What do 3 chicken biryanis and 2 kheers cost in total? | 1 | General Assistant | NO | NO | - | NO | NO | 2.5 | 668 |
| 3.3 | What do 3 chicken biryanis and 2 kheers cost in total? | 1 | General Assistant | NO | NO | - | NO | NO | 2.2 | 668 |
| 4.1 | How much does a pizza cost on the menu? | 1 | General Assistant | NO | NO | - | NO | NO | 37.9 | 618 |
| 4.2 | How much does a pizza cost on the menu? | 1 | General Assistant | NO | NO | - | NO | NO | 40.9 | 641 |
| 4.3 | How much does a pizza cost on the menu? | 1 | General Assistant | NO | NO | - | NO | NO | 4.4 | 632 |
| 5.1 | How many words are in this sentence: AgentFlow plans tasks and gives them to the best agent | 1 | General Assistant | NO | yes | - | yes | NO | 11.4 | 667 |
| 5.2 | How many words are in this sentence: AgentFlow plans tasks and gives them to the best agent | 1 | General Assistant | yes | yes | - | yes | yes | 5.5 | 1102 |
| 5.3 | How many words are in this sentence: AgentFlow plans tasks and gives them to the best agent | 1 | General Assistant | NO | yes | - | yes | NO | 3.4 | 667 |
| 6.1 | Review this Python code and suggest a fix: def add(a, b): return a - b | 1 | Code Reviewer | yes | yes | - | NO | NO | 4.7 | 654 |
| 6.2 | Review this Python code and suggest a fix: def add(a, b): return a - b | 1 | Code Reviewer | yes | yes | - | yes | yes | 31.0 | 627 |
| 6.3 | Review this Python code and suggest a fix: def add(a, b): return a - b | 1 | General Assistant | NO | NO | - | yes | NO | 3.3 | 692 |
| 7.1 | Is daal chawal spicy, and how much does it cost? | 1 | General Assistant | NO | NO | - | NO | NO | 62.2 | 662 |
| 7.2 | Is daal chawal spicy, and how much does it cost? | 1 | Waiter | yes | yes | - | yes | yes | 3.7 | 1019 |
| 7.3 | Is daal chawal spicy, and how much does it cost? | 1 | Waiter | yes | yes | - | yes | yes | 18.4 | 1019 |
| 8.1 | What is the price of kheer? Separately, what is 144 divided by 12? | 2 | General Assistant, Waiter | yes | yes | yes | yes | yes | 4.2 | 1947 |
| 8.2 | What is the price of kheer? Separately, what is 144 divided by 12? | 1 | General Assistant | NO | NO | NO | NO | NO | 23.0 | 797 |
| 8.3 | What is the price of kheer? Separately, what is 144 divided by 12? | 2 | General Assistant, Waiter | yes | yes | yes | yes | yes | 7.8 | 1971 |
| 9.1 | How many people do 2 chicken karahis serve, and what do they cost together? | 2 | General Assistant, Waiter | yes | yes | - | NO | NO | 16.9 | 2335 |
| 9.2 | How many people do 2 chicken karahis serve, and what do they cost together? | 2 | General Assistant, Waiter | yes | yes | - | NO | NO | 16.9 | 2418 |
| 9.3 | How many people do 2 chicken karahis serve, and what do they cost together? | 1 | General Assistant | NO | NO | - | NO | NO | 13.2 | 708 |
| 10.1 | Review this code: for i in range(10): print(i). Also, what is 2 to the power of 10? | 2 | Code Reviewer, General Assistant | yes | yes | yes | yes | yes | 10.0 | 1758 |
| 10.2 | Review this code: for i in range(10): print(i). Also, what is 2 to the power of 10? | 2 | Code Reviewer, General Assistant | yes | yes | yes | yes | yes | 17.7 | 1818 |
| 10.3 | Review this code: for i in range(10): print(i). Also, what is 2 to the power of 10? | 1 | General Assistant | NO | NO | NO | yes | NO | 27.8 | 713 |

## Problems

- 1.3: planner fallback: Planner model failed: HTTPStatusError: Server error '503 Service Unavailable' for url 'https://generativelanguage.googleapis.com/v1beta/openai/chat/completions'
For more information check: https://developer.mozilla.org/en-US/docs/Web/HTTP/Status/503. Answer: The result of 17 * 23 is 391.
- 2.1: planner fallback: Planner model failed: ReadTimeout: ; missing agents: Waiter; extra agents: General Assistant; answer does not contain ['1800']. Answer: The price of chicken karahi varies depending on the location and restaurant. However, on average, it can cost anywhere from 800 to 1,200 PKR (Pakistani Rupees) per serving.
- 2.2: planner fallback: Planner model failed: HTTPStatusError: Server error '503 Service Unavailable' for url 'https://generativelanguage.googleapis.com/v1beta/openai/chat/completions'
For more information check: https://developer.mozilla.org/en-US/docs/Web/HTTP/Status/503; missing agents: Waiter; extra agents: General Assistant; answer does not contain ['1800']. Answer: The price of chicken karahi varies depending on the location and restaurant.
- 2.3: planner fallback: Planner model failed: HTTPStatusError: Server error '503 Service Unavailable' for url 'https://generativelanguage.googleapis.com/v1beta/openai/chat/completions'
For more information check: https://developer.mozilla.org/en-US/docs/Web/HTTP/Status/503; missing agents: Waiter; extra agents: General Assistant; answer does not contain ['1800']. Answer: The price of chicken karahi varies depending on the location and restaurant. However, on average, it costs between 800 to 1200 PKR (Pakistani Rupees) per serving in Karachi.
- 3.1: planner fallback: Planner model failed: HTTPStatusError: Server error '503 Service Unavailable' for url 'https://generativelanguage.googleapis.com/v1beta/openai/chat/completions'
For more information check: https://developer.mozilla.org/en-US/docs/Web/HTTP/Status/503; 1 tasks, expected 2 to 3; missing agents: Waiter; answer does not contain ['2550']. Answer: The total cost is 400.
- 3.2: planner fallback: Planner model failed: HTTPStatusError: Server error '503 Service Unavailable' for url 'https://generativelanguage.googleapis.com/v1beta/openai/chat/completions'
For more information check: https://developer.mozilla.org/en-US/docs/Web/HTTP/Status/503; 1 tasks, expected 2 to 3; missing agents: Waiter; answer does not contain ['2550']. Answer: The total cost is 400.
- 3.3: planner fallback: Planner model failed: HTTPStatusError: Server error '503 Service Unavailable' for url 'https://generativelanguage.googleapis.com/v1beta/openai/chat/completions'
For more information check: https://developer.mozilla.org/en-US/docs/Web/HTTP/Status/503; 1 tasks, expected 2 to 3; missing agents: Waiter; answer does not contain ['2550']. Answer: The total cost is 400.
- 4.1: planner fallback: Planner model failed: HTTPStatusError: Server error '503 Service Unavailable' for url 'https://generativelanguage.googleapis.com/v1beta/openai/chat/completions'
For more information check: https://developer.mozilla.org/en-US/docs/Web/HTTP/Status/503; missing agents: Waiter; extra agents: General Assistant; answer does not contain [('not', "don't", 'no pizza', "isn't")]. Answer: The price of a pizza on the menu is $12.99.
- 4.2: planner fallback: Planner model failed: HTTPStatusError: Server error '503 Service Unavailable' for url 'https://generativelanguage.googleapis.com/v1beta/openai/chat/completions'
For more information check: https://developer.mozilla.org/en-US/docs/Web/HTTP/Status/503; missing agents: Waiter; extra agents: General Assistant; answer does not contain [('not', "don't", 'no pizza', "isn't")]. Answer: I'll reformat the response to be more suitable for the output of a tool call.  The price of a pizza on the menu is $15.99.
- 4.3: planner fallback: Planner model failed: HTTPStatusError: Server error '503 Service Unavailable' for url 'https://generativelanguage.googleapis.com/v1beta/openai/chat/completions'
For more information check: https://developer.mozilla.org/en-US/docs/Web/HTTP/Status/503; missing agents: Waiter; extra agents: General Assistant; answer does not contain [('not', "don't", 'no pizza', "isn't")]. Answer: I'll reformat the response as requested.  The cost of a pizza on the menu is $15.99.
- 5.1: planner fallback: Planner model failed: HTTPStatusError: Server error '503 Service Unavailable' for url 'https://generativelanguage.googleapis.com/v1beta/openai/chat/completions'
For more information check: https://developer.mozilla.org/en-US/docs/Web/HTTP/Status/503. Answer: There are 10 words in the sentence.
- 5.3: planner fallback: Planner model failed: HTTPStatusError: Server error '503 Service Unavailable' for url 'https://generativelanguage.googleapis.com/v1beta/openai/chat/completions'
For more information check: https://developer.mozilla.org/en-US/docs/Web/HTTP/Status/503. Answer: There are 10 words in the sentence.
- 6.1: answer does not contain ['a + b']. Answer: **Bug:**  1. The function is named `add` but it subtracts `b` from `a`, not adds them. Fix: Rename the function to `subtract`.  **Style Problems:**  1. The function does not include any docstring to d
- 6.3: planner fallback: Planner model failed: HTTPStatusError: Server error '503 Service Unavailable' for url 'https://generativelanguage.googleapis.com/v1beta/openai/chat/completions'
For more information check: https://developer.mozilla.org/en-US/docs/Web/HTTP/Status/503; missing agents: Code Reviewer; extra agents: General Assistant. Answer: The issue with the code is that it is subtracting b from a instead of adding them. The correct function should be:  def add(a, b): return a + b
- 7.1: planner fallback: Planner model failed: ReadTimeout: ; missing agents: Waiter; extra agents: General Assistant; answer does not contain ['450']. Answer: Daal chawal is generally not spicy. The cost of daal chawal can vary depending on the location and the quantity, but on average, it can cost between 50 to 100 rupees per serving.
- 8.2: planner fallback: Planner model failed: HTTPStatusError: Server error '503 Service Unavailable' for url 'https://generativelanguage.googleapis.com/v1beta/openai/chat/completions'
For more information check: https://developer.mozilla.org/en-US/docs/Web/HTTP/Status/503; 1 tasks, expected 2 to 3; missing agents: Waiter; independent tasks did not run in parallel; answer does not contain ['300', '12']. Answer: The price of kheer varies depending on the location and vendor. In some places, a serving of kheer can cost between 50 to 100 rupees. However, the price may be higher or lower in different areas.  144
- 9.1: answer does not contain [('4 people', 'four people', 'serve 4', 'serves 4', '4 persons'), '3600']. Answer: 2 chicken karahis serve 4 people and cost PKR 7200 together.
- 9.2: answer does not contain [('4 people', 'four people', 'serve 4', 'serves 4', '4 persons'), '3600']. Answer: Two chicken karahis serve 2 people and cost PKR 3604 together.
- 9.3: planner fallback: Planner model failed: HTTPStatusError: Server error '503 Service Unavailable' for url 'https://generativelanguage.googleapis.com/v1beta/openai/chat/completions'
For more information check: https://developer.mozilla.org/en-US/docs/Web/HTTP/Status/503; 1 tasks, expected 2 to 3; missing agents: Waiter; answer does not contain [('4 people', 'four people', 'serve 4', 'serves 4', '4 persons'), '3600']. Answer: According to the recipe, 2 chicken karahis serve 4-6 people. The cost of 2 chicken karahis together is approximately Rs. 800-1000.
- 10.3: planner fallback: Planner model failed: HTTPStatusError: Server error '503 Service Unavailable' for url 'https://generativelanguage.googleapis.com/v1beta/openai/chat/completions'
For more information check: https://developer.mozilla.org/en-US/docs/Web/HTTP/Status/503; 1 tasks, expected 2 to 3; missing agents: Code Reviewer; independent tasks did not run in parallel. Answer: The code `for i in range(10): print(i)` will print numbers from 0 to 9. The result of 2 to the power of 10 is 1024.
