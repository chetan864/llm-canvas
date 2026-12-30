# Model canvas
Claude, ChatGPT and Gemini argue over how to build a small web page. It uses only those three, and works with your free accounts. You settle their disagreements. The page then runs the build, has errors fixed, and a second model judges the result.

Website: https://chetan864.github.io/llm-canvas/

## What happens in a run
1. **Ideas and critique.** Each ticked model suggests an approach, then points out flaws in the others.
2. **Your call.** You pick a side where they disagree, or overrule them.
3. **Tests first.** A model that is not the builder writes the tests before anything is built.
4. **Build and fix.** The page runs in a sandbox. Failures go back for up to 3 fixes.
5. **Judge.** If every check passes, a second model judges it against the requirements. You can mark a verdict wrong.
6. **Was the team worth it?** One model builds the same thing alone, and the tests decide which is better.

## Free, or automatic
| | How it runs | What you need |
|---|---|---|
| Free | You copy each prompt into your own Claude, ChatGPT or Gemini and paste the reply back, about 7 times | Free accounts on their websites |
| Gemini by itself | Gemini's steps run without copying | A free key from Google AI Studio |
| Automatic | Everything runs by itself | Credit on OpenRouter, or your own keys |

By hand, Gemini does the critique and finds the disagreements in one step, to save you copying.

**Watch a sample run** shows the flow with replies we wrote. It always builds the same counter and never answers your request.

The website has no spending limit of its own, so set one on OpenRouter before you add credit. The API has a limit on every run.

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
**Make it automatic** signs a visitor in at OpenRouter, for example with Google. There is nothing for you to set up: no Google client ID, no server, no secret.

| Visitor | What happens |
|---|---|
| Not signed in, or no credit | Copy and paste with their free accounts |
| Has credit | Claude, GPT and Gemini run by themselves, paid from the credit |
| Credit runs out | Back to copy and paste, even in the middle of a run |

Claude and ChatGPT are free to people on their own websites, but not to apps. That is why the free way needs copying.

## Keys
The sign-in key stays in the visitor's browser tab and is sent only to OpenRouter. Visitors can enter their own Anthropic, OpenAI or Google key instead, which is used for that company's models. Never commit a key.

## Fonts
Funnel Display and Funnel Sans are built into index.html. Copyright 2024 The Funnel Project Authors, [SIL Open Font License 1.1](https://openfontlicense.org). The MIT licence covers the rest.
