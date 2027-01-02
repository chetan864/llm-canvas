# Model canvas

Your team asks for small calculators, checklists and forms, and nobody has time to build them. With Model canvas, a request from your help desk, chat or script becomes a tested one-page web tool.

Claude, ChatGPT and Gemini discuss the request, a person on your side decides where they disagree, and the build is run and checked in a real browser before you get it.

## Try it with no key and no cost

```
pip install model-canvas
python -m playwright install chromium
model-canvas build "a counter" --demo
```

You'll be asked to pick a side, and then a tested page is saved as `tool.html`. The demo always makes a counter, whatever you ask for. You need Python 3.10 or newer. On Linux, add `--with-deps` to the second command.

## Use real models

Set one, two or three keys. One is enough, and a Gemini key from https://aistudio.google.com/apikey can be free, with daily limits. Claude and ChatGPT keys need credit in your account there.

```
export GEMINI_API_KEY=your-gemini-key
export ANTHROPIC_API_KEY=your-claude-key
export OPENAI_API_KEY=your-chatgpt-key
model-canvas build "a bill splitter"
```

In Windows Command Prompt, use `set` instead of `export`. With one key, that model does every job, so it also judges its own work. A run stops before it passes $0.50 by our estimate, unless you change it with `--limit`.

## Open the whole team on your computer

```
pip install -U "model-canvas[langgraph]"
model-canvas app --engine langgraph
```

Or with Microsoft's engine, on Python 3.11 or newer:

```
pip install -U "model-canvas[microsoft]"
model-canvas app --engine microsoft
```

Your browser opens the same page as the [website](https://chetan864.github.io/llm-canvas/), running on your own computer. Choose the architect, the builder, the tester and the engine. Press "Watch a sample run" to try it with no key and no cost.

- **Built-in** works exactly as on the website.
- **LangGraph** saves each answer on your computer, so a stopped run can carry on after you close the app. It can also wait for you to approve the design. Keys are never saved.
- **Microsoft Agent Framework** does the same as LangGraph, for teams that already build with Microsoft's tools. No Azure or Microsoft account is needed.

[How the engines differ](https://chetan864.github.io/llm-canvas/how-it-works.html#engines), and a [step-by-step runbook](https://chetan864.github.io/llm-canvas/runbook.html#langgraph).

## Call it from your own systems

```
model-canvas api --demo
```

This starts an HTTP API on your computer and prints its address and token. It can also send messages to Slack, Teams, Google Chat, email, AWS, Azure and Google Cloud.

- [Setup, every call and a runbook](https://chetan864.github.io/llm-canvas/api.html)
- [Connect your cloud and apps](https://github.com/chetan864/llm-canvas/tree/main/deploy/connect)

## Safety

- You run it yourself. Requests and code go straight to Anthropic, OpenAI and Google with your own keys, and nothing is sent to us. Never commit a key.
- Each build is tested in a locked browser frame with no route to your network, files or keys.
- Text from one model is marked as data before another reads it. This lowers the risk of prompt injection but can't remove it, so read the code before you use it.

## What to expect

It makes small, one-page web tools, not changes to code you already have. `model-canvas app` has finished a first real run with LangGraph and one with Microsoft Agent Framework. The `build` command and the API have been tested with sample replies and a real browser, but not yet with live models, so please [tell us what breaks](https://github.com/chetan864/llm-canvas/issues).

There is also a [website](https://chetan864.github.io/llm-canvas/) that needs no installation, where the three work as architect, builder and tester.

Need it to read from or write to your own database or system, or to handle large amounts of data? We can add it: write to chetan.vs9202@gmail.com. [Pro](https://chetan864.github.io/llm-canvas/buy.html) keeps your API, LangGraph and Microsoft runs, and lists what your API runs cost, for $39 once plus tax ([how to install it](https://chetan864.github.io/llm-canvas/runbook.html#pro)). [Enterprise](https://chetan864.github.io/llm-canvas/company.html) adds company sign-in and approvals, and starts with a free 30-day pilot.

Free and open source under the MIT licence. This whole app is also for sale, to anyone who wants to own it: write to chetan.vs9202@gmail.com.
