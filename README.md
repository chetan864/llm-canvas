# Model canvas
One sign-in, three AIs, finished software. Gemini designs it, Claude builds it and ChatGPT tests it. They ask each other questions by name until it works, then hand over the app and its documents.

Website: https://chetan864.github.io/llm-canvas/

## Two ways to use it
**Start automatically.** One Google sign-in through OpenRouter, with a little credit. The three talk to each other by themselves, as described below. Nothing to copy.

**Try it free.** No new account, no payment and no key. You use the Claude, ChatGPT and Gemini accounts you are already logged in to, and carry about four messages by copy and paste:

1. Press **Copy and open Gemini**. Paste the message there and send it.
2. Copy the answer, come back and press **Paste Gemini's answer**. If you allow it once, later answers are picked up by themselves in browsers that support it. The page reads the clipboard only while it waits for an answer.
3. The next card is for ChatGPT, then Claude, then ChatGPT again. If a check fails, Claude gets one or two more messages.

The page tells you if you paste the wrong thing. If one AI won't do its step or is at its limit, another can take over that step. The answers are kept in the tab until the run ends, so a reload carries on where you were. The three do not discuss with each other in this mode. You get the app, the high-level design with its diagrams, the technology stack, the tester document and the conversation. The page never sees your logins.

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
The sign-in goes through OpenRouter, which needs credit, because Claude and ChatGPT have no free access for apps. **Low-cost versions** is the usual setting and stops a run before it passes $0.50. **Strongest versions** stops at $3. Without credit, use the free mode. **Watch a sample run** calls no AI and always makes the same counter.

## API and command line
The API still uses the earlier flow: the three argue, a person settles the disagreements, and the build is tested. It will move to the team flow next. It runs on your computer or server, with your own OpenRouter key.

```
pip install "git+https://github.com/chetan864/llm-canvas"
python -m playwright install chromium
model-canvas api --demo                      # sample replies: no key, no cost, always a counter
model-canvas build "a bill splitter"         # a real run in the terminal, with OPENROUTER_API_KEY set
```

It can also tell Slack, Teams, Google Chat, email or your AWS, Azure or Google Cloud function when a person is needed or a tool is ready: [deploy/connect](deploy/connect).

The window or app that calls it reads two settings: `CANVAS_URL`, the address printed at the start, and `CANVAS_TOKEN`, its token. No address is written into any example.

To ask, decide and get the finished page inside Slack: `model-canvas api --slack slack.json`. Setup is in [deploy/connect](deploy/connect).

This free version is ready to try and to pilot with one team. It keeps runs in memory, and names sent through the API are not checked. A company edition with sign-in, approvals, history, a monthly budget and your own AI models is built and being tested. It is not on sale yet.

Runbook for free mode, with a diagram: https://chetan864.github.io/llm-canvas/runbook.html

Setup, every call, safety and a runbook: https://chetan864.github.io/llm-canvas/api.html

Tests: `pip install ".[test]"`, then `pytest`. The API reuses the website's sandbox code, and a test checks that the two stay the same.

## Plans
Everything here is free. Pro and Enterprise add a history, a monthly budget, approvals and company sign-in. They open soon: https://chetan864.github.io/llm-canvas/#plans

## Safety
- Builds run in a sandboxed frame that cannot read your sign-in or keys, this page or browser storage, or send network requests. If a build tries to leave its page, Chrome may open a bare connection to that site before the request is blocked.
- Replies from models are marked as data before another model reads them. This lowers the risk of prompt injection but cannot remove it.
- A downloaded build runs outside the sandbox. Read it before you open it.

## Publish on GitHub Pages
1. Create a public repo and upload everything here, keeping the folders.
2. Settings > Pages > Deploy from a branch > main, / (root).
3. Your site: https://<username>.github.io/<repo>/

## Sign-in
**Sign in with Google** opens OpenRouter, where the visitor picks Google. There is nothing for you to set up: no Google client ID, no server, no secret. The newest versions of the three are read from OpenRouter's list at each sign-in. No other company's model ever stands in.

## Keys
The sign-in key stays in the visitor's browser tab and is sent only to OpenRouter. Visitors can enter their own Anthropic, OpenAI or Google key instead, which is used for that company's models. Never commit a key.

## Fonts
Funnel Display and Funnel Sans are built into index.html. Copyright 2024 The Funnel Project Authors, [SIL Open Font License 1.1](https://openfontlicense.org). The MIT licence covers the rest.
