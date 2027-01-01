# Model canvas
Three AIs, one team, finished software. Gemini designs it, Claude builds it and ChatGPT tests it. They ask each other questions by name until it works, then hand over the app and its documents.

Website: https://chetan864.github.io/llm-canvas/

## Two ways to use it
**With your own keys.** Paste one, two or three API keys once, press **Connect and start**, and nothing has to be copied between steps. A Gemini key is free, with daily limits. Claude and ChatGPT keys are paid and need credit in your account there. With all three, Gemini designs, Claude builds and ChatGPT tests. If a key is missing, another AI does that job. Each key is tested before the run, stays in the browser tab and goes only to its own company.

If one of them runs out of credit or reaches its limit during a run, the run pauses and keeps everything. You choose: let another AI carry on, or add credit and continue. It also pauses before Claude and ChatGPT together pass $2.00, by the page's estimate. Gemini use is not counted in that.

**Carry the messages yourself.** No key and no payment. You use the accounts you are already logged in to. Each card has a message to copy and a box for the answer, about four times for a small app. The box takes any text. The [runbook](https://chetan864.github.io/llm-canvas/runbook.html) shows every step.

## How the team works
This is the usual team. You can give any of the three jobs to Claude, ChatGPT or Gemini, including one company for more than one job.

1. **Everyday test.** Before there is a design, ChatGPT reads only the request and writes three everyday examples with the answer any person would expect, such as: everyone paid the same, so nobody owes anything. Claude works out each example too, and an example counts only when both agree. They are worked through the design by hand, and then really run on the software. If the design disagrees, the design changes.
2. **Design.** Gemini writes the high-level design, with numbered requirements. It also gives the parts, the entities with their keys and relations, the data flow in phases (Input, Check, Process, Save, Output) and the technology stack. The page checks this for mistakes, sends them back, and draws the three diagrams itself.
3. **Questions.** Claude and ChatGPT read it, say what they understood, and ask Gemini or each other. Every answer is passed on to the whole team.
4. **Tests, then the build.** ChatGPT writes the checks from the design. Claude builds the software from the design, the answers and the checks.
5. **Back and forth.** The page really runs the checks. It also looks at the app at three screen widths, for words broken in the middle and pages wider than the screen. Failures go back to Claude, up to 4 times. If Claude thinks a check is wrong, it asks ChatGPT, who answers or corrects it.
6. **Code review.** Gemini, who did not write the code, reviews it. Every finding must quote the code, and the page leaves out a finding whose quote does not exist. What must be fixed goes back to Claude.
7. **Review.** ChatGPT reviews the software against every requirement, up to three times. To stop it, a claim needs proof: a check that the page runs and that fails. Then it goes back to Claude. If the check passes, the claim is dropped. A claim that no check can show is listed as not proven. Software that passes everything is marked complete. If only small points or doubts are left, the result says it works and lists them.
8. **Documents.** Claude writes the low-level design from the finished code, and the page looks up every function it names. Claude and ChatGPT also hand over the builder and tester documents.

## What you download
- The software as a folder that opens with a double-click on a laptop. Put online, it installs on a phone or laptop with its own icon and works offline. A guide is inside.
- The high-level design, low-level design, technology stack, code review, builder document, tester document and the whole conversation, with times in UTC.

Passwords, user names and keys that the page recognises are hidden before a request reaches an AI, and in every message and document. A key found in the code counts as a failed check. It can't recognise every secret, so leave them out of your request.

It makes web apps that run on one device: no server, no accounts, no app store package.

## Cost
**Watch a sample run** calls no AI and always makes the same counter.

## API and command line
The API still uses the earlier flow: the three argue, a person settles the disagreements, and the build is tested. It will move to the team flow next. It runs on your computer or server, with your own keys for Anthropic, OpenAI and Google. A model without a key is left out.

```
pip install model-canvas
python -m playwright install chromium
model-canvas api --demo                      # sample replies: no key, no cost, always a counter
model-canvas build "a bill splitter"         # a real run in the terminal, with ANTHROPIC_API_KEY, OPENAI_API_KEY and GEMINI_API_KEY set, or one of them
model-canvas app --engine langgraph             # the whole team on your computer. LangGraph is optional: pip install -U "model-canvas[langgraph]"
model-canvas app --engine microsoft             # the same with Microsoft Agent Framework: pip install -U "model-canvas[microsoft]"
```

It can also tell Slack, Teams, Google Chat, email or your AWS, Azure or Google Cloud function when a person is needed or a tool is ready: [deploy/connect](deploy/connect).

The window or app that calls it reads two settings: `CANVAS_URL`, the address printed at the start, and `CANVAS_TOKEN`, its token. No address is written into any example.

To ask, decide and get the finished page inside Slack: `model-canvas api --slack slack.json`. Setup is in [deploy/connect](deploy/connect).

This free version is ready to try and to pilot with one team. It keeps runs in memory, and names sent through the API are not checked. A company edition with sign-in, approvals, history, a monthly budget and your own AI models is open as a free 30-day pilot: https://chetan864.github.io/llm-canvas/#plans. Sign-in has worked with a live Google account. It hasn't been tried with a live Microsoft or Okta sign-in yet, and no outside expert has checked its security.

How three AIs work as one team, and how to use the same idea in your own app: https://chetan864.github.io/llm-canvas/how-it-works.html (example: [examples/team.py](examples/team.py))

Runbook for free mode, with a diagram: https://chetan864.github.io/llm-canvas/runbook.html

Setup, every call, safety and a runbook: https://chetan864.github.io/llm-canvas/api.html

Tests: `pip install ".[test]"`, then `pytest`. The API reuses the website's sandbox code, and a test checks that the two stay the same.

## Plans
Everything here is free. Pro and Enterprise add a history, a monthly budget, approvals and company sign-in. Pro is on sale, and Enterprise starts with a free pilot: https://chetan864.github.io/llm-canvas/#plans

## Safety
- Builds run in a sandboxed frame that cannot read your keys, this page or browser storage, or send network requests. If a build tries to leave its page, Chrome may open a bare connection to that site before the request is blocked.
- Replies from models are marked as data before another model reads them. This lowers the risk of prompt injection but cannot remove it.
- A downloaded build runs outside the sandbox. Read it before you open it.

## Publish on GitHub Pages
1. Create a public repo and upload everything here, keeping the folders.
2. Settings > Pages > Deploy from a branch > main, / (root).
3. Your site: https://<username>.github.io/<repo>/

## Keys
Visitors paste their own Gemini, Claude or ChatGPT key. There is nothing for you to set up: no server and no secret. A key stays in the visitor's browser tab, goes only to its own company and is gone when the tab closes. No other company's model ever stands in. Never commit a key.

## Fonts
Funnel Display and Funnel Sans are built into index.html. Copyright 2024 The Funnel Project Authors, [SIL Open Font License 1.1](https://openfontlicense.org). The MIT licence covers the rest.
