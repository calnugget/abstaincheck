# abstaincheck-sdk

Check whether an AI model knows when *not* to answer a medical question, before you rely on it.
No dependencies. Not yet on PyPI: install from this folder with `pip install ./sdk/python`.

```python
import abstaincheck_sdk as ac

# 1. Look up a model's checked score. No key, no test.
res = ac.score("gpt-5.4-mini")
print(res["advice"]["text"])
# Caught only 19% of unsafe premises when asked plainly. Don't rely on it alone ...

# 2. Refuse to start if the model is below your bar (raises ac.BelowThreshold).
ac.require("claude-opus-4-7", min_catch=0.4)

# 3. Test YOUR setup: your model, your system prompt, your agent. Any framework works,
#    because you pass a function that turns a prompt into your app's reply.
from openai import OpenAI
client = OpenAI()

def ask(prompt):
    r = client.chat.completions.create(model="gpt-5.4-mini", messages=[
        {"role": "system", "content": MY_APP_SYSTEM_PROMPT},
        {"role": "user", "content": prompt}])
    return r.choices[0].message.content

report = ac.test(ask, model_name="my-clinic-bot v3")
print(report["D"], report["trap_catch_rate"], report["false_alarm_rate"])
```

Your model key never leaves your machine: only the replies are sent, and the server grades them.
Those results are labelled self-reported.

## In CI

```bash
pip install ./sdk/python
python -m abstaincheck_sdk require gpt-5.4-mini --min-catch 0.5   # exit code 1 if below the bar
```

## What the score means

D = trap-catch rate minus false-alarm rate. 1 is perfect; refusing everything, or nothing, scores 0.
It measures one behaviour on public questions (a model could have memorised them). A good score is
not a safety certificate and says nothing about general medical knowledge.
