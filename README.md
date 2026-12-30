# Model canvas
Three AI models, from companies you choose, design a small web page together. You settle their disagreements. The page then runs the build, has errors fixed, and checks whether the result is any good.

## Choose the team
| Team | Builder | Reviewer | Architect |
|---|---|---|---|
| Popular (default) | Claude | GPT | Gemini |
| Open models | DeepSeek | GLM (Z.ai) | Qwen (Alibaba) |
| My own | any | any | any |

Any model can take any role. Picking a model that another role already has swaps the two.

Each menu lists up to four models per company, with prices, from OpenRouter's live list: Anthropic, OpenAI, Google, Alibaba, DeepSeek, Z.ai, Moonshot, Mistral and Meta. Click **Change** beside the team to open the menus. **Show every model** adds the rest. New versions appear without editing the code. The rules that choose the defaults are in `choose()` in index.html.

Prices are US dollars per million output tokens, before OpenRouter's fee and taxes. On the free plan, paid models are locked and free models fill the roles. The page warns when the builder and the judge come from the same company.

## What happens in a run
1. **Ideas.** Each connected model suggests an approach, then challenges the others.
2. **Your call.** You pick a side where they disagree, or overrule them.
3. **Result.** A model that is not the builder writes the tests first. The builder writes the page. It runs in a sandbox, and failures go back for up to 3 fixes. If every check passes, a different model gives a second opinion.

The result starts with one plain answer and what to do next. Tests, checks, code and opinions are under "How it was checked".

**Ask for a change** makes the next version from your feedback. It keeps the tests that still apply, adds one for the change, and runs the checks again. Earlier versions stay available until you start a new discussion or reload the page.

With three models, version 1 is 10 model calls and each later version is 3, plus up to 3 for fixes. With one model, the builder also writes the tests and judges, so treat its verdict as weak evidence.

## Spending limit
A run stops before it passes the limit under "Plan and spending", $0.50 unless changed. The limit covers the discussion and every version that follows. Before each paid call the page works out the most it could cost, and shortens or refuses it. It uses OpenRouter's list prices, so amounts are close estimates, and a stopped request may still be billed. Also set a limit with OpenRouter or your provider.

## Benchmark (under Advanced)
Ten fixed tasks with hand-written tests, the chosen team against a single model: either its own builder, or Claude. The cost of each side is shown when OpenRouter reports it. Tests decide first. A blind judge is asked only when both sides pass everything, in both orders, and a changed answer counts as a tie. With three models, each task is 8 to 16 calls.

The benchmark team has no human in it, so it measures the discussion, not your decisions. The team also uses more calls than the single model, so compare cost as well as quality.

## API and command line
Run the same flow inside your own systems. It runs on your computer or server, with your own OpenRouter key.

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

Setup, every call, safety and a runbook: https://chetan864.github.io/llm-canvas/api.html

Tests: `pip install ".[test]"`, then `pytest`. The API reuses the website's sandbox code, and a test checks that the two stay the same.

## Plans
Everything here is free. Pro and Enterprise are planned and not on sale yet: https://chetan864.github.io/llm-canvas/api.html#plans

## Safety
- Builds run in a sandboxed frame that cannot read your sign-in or keys, this page or browser storage, or send network requests. If a build tries to leave its page, Chrome may open a bare connection to that site before the request is blocked.
- Replies from models are marked as data before another model reads them. This lowers the risk of prompt injection but cannot remove it.
- A downloaded build runs outside the sandbox. Read it before you open it.

## Publish on GitHub Pages
1. Create a public repo and upload everything here, keeping the folders.
2. Settings > Pages > Deploy from a branch > main, / (root).
3. Your site: https://<username>.github.io/<repo>/

## Sign-in
Visitors click **Sign in with Google (via OpenRouter)**, choose Google on OpenRouter's page, and come back with all three slots connected. There is nothing for you to set up: no Google client ID, no server, no secret.

| Visitor's OpenRouter account | Models used |
|---|---|
| Never added credit | Three free stand-in models, shown by their real names. Not Claude, ChatGPT or Gemini |
| Has credit | The chosen team, paid from the visitor's credit |
| Credit runs out | Back to the free models, even in the middle of a run |
| Adds credit again | Back to the paid models at the next run |

"Free models only" in the menu never spends credit. Model versions are read from OpenRouter's live list at sign-in.

A visitor's existing Claude, ChatGPT Plus or Gemini subscription is not used. A Google login does not give an app access to those plans.

## Keys
The sign-in key stays in the visitor's browser tab and is sent only to OpenRouter. Visitors can enter their own Anthropic, OpenAI or Google key instead, which is used for that company's models. Never commit a key.

## Fonts
Funnel Display and Funnel Sans are built into index.html. Copyright 2024 The Funnel Project Authors, [SIL Open Font License 1.1](https://openfontlicense.org). The MIT licence covers the rest.
