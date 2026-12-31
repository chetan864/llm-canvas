# Connect Model canvas to your cloud and apps

It works both ways. Your systems call the API, and the API sends messages when a person is needed or a tool is ready.

## 1. Your systems call Model canvas

Run the API on your own server, behind your own HTTPS gateway. Make a key for each app:

```
model-canvas api --keys keys.json --new-key help-desk --per-minute 30
model-canvas api --keys keys.json --host 0.0.0.0 --allow-network --links links.json
```

Every call is `POST https://YOUR-ADDRESS/v1/runs` with the headers `Authorization: Bearer KEY` and `Content-Type: application/json`, and a body such as `{"task": "A bill splitter", "limit_usd": 0.25}`.

| From | How |
|---|---|
| AWS Lambda, Azure Functions, Google Cloud Run | `canvas_client.py` in this folder: `start()`, `decide()` and `result()` |
| AWS EventBridge | A connection with an API key named `Authorization` and the value `Bearer KEY`, an API destination with the address above, and a rule that sends the body |
| Azure Logic Apps, Power Automate | An HTTP action with the address, headers and body above. Read the key from Key Vault |
| Google Cloud Workflows | An `http.post` step with the address, headers and body above. Read the key from Secret Manager |
| Jira, ServiceNow, Zendesk and other apps | Their "send web request" or outgoing webhook action, with the same address, headers and body |

Each run can spend up to its `limit_usd`. Set `--per-minute` on the key, so a faulty automation can't start hundreds.

## 2. Model canvas tells your systems

List the places in one file, like `links.json` in this folder. Keep only the ones you need. Passwords and secret addresses stay in environment variables, and the file holds only their names.

```
model-canvas test-links links.json
model-canvas api --links links.json
```

| Type | What you need |
|---|---|
| `slack` | An incoming webhook address from a Slack app |
| `teams` | A webhook address from the Workflows app in Teams. The old connector addresses no longer work |
| `google-chat` | A webhook address from the space's settings (Apps and integrations) |
| `email` | Your mail server: `host`, `port` (587 or 465), `user`, `from` and `to`. It always uses an encrypted connection. It signs in with a user name and password, so Gmail needs an app password. Microsoft 365 turns this kind of sign-in off by default for new organisations, so there use a mail relay |
| `webhook` | Any HTTPS address, and a secret of 24 or more characters |

Settings for any type:

- `events`: any of `decision.needed`, `tool.ready`, `run.failed` and `tool.approved`. All of them if left out. Only the company edition sends `tool.approved`. There, use it instead of `tool.ready` to collect pages, because a page is held back until then.
- `details`: `true` adds the task and what the models disagree on. Without it, a message holds only the run's id, state, version and cost.
- `open_url`: a link to your own page, such as `https://tools.example.com/runs/{run}`.

These are messages only. To answer inside Slack, use the next section. For Teams, Google Chat or email, your app shows the choices and sends the answer to `/v1/decision`.

Messages that fail are tried again for about 13 minutes. They are lost if the API stops, so also check `/v1/run` for anything important. `GET /v1/links` shows whether the last message to each place arrived.

## 3. Work inside Slack

Someone types `/canvas a bill splitter`. The disagreements appear in a thread, a listed person picks a side and presses **Build**, and the page arrives in the same thread. **Ask for a change** makes the next version. The program calls out to Slack, so it needs no public address.

1. At api.slack.com/apps, choose **Create New App**, then **From a manifest**, and paste `slack-manifest.json` from this folder. Install it to your workspace.
2. Copy the bot token (`xoxb-`) from **OAuth & Permissions**. Under **Basic Information**, make an app-level token (`xapp-`) with the scope `connections:write`.
3. Invite the app to one channel. Put that channel's id in `slack.json`. An id is at the bottom of the channel's details.
4. Start it:

```
pip install slack_sdk
export SLACK_BOT_TOKEN="xoxb-..."
export SLACK_APP_TOKEN="xapp-..."
model-canvas api --slack slack.json
```

| Setting | What it does |
|---|---|
| `channels` | The only channels where it works |
| `people` | Who may ask. Everyone in those channels if left out. People from other workspaces never can |
| `deciders` | Who may pick a side and build. Anyone who may ask, if left out |
| `limit_usd` | The most one run may spend. $0.25 if left out |
| `daily_limit_usd` | The most Slack may start in one day (UTC). $5 if left out. The count starts again if the API restarts, so also set a limit in your accounts at Anthropic, OpenAI and Google |

Everyone in the channel sees the task, the choices and the page.

## 4. Save finished tools in your cloud

These small functions check the signature, collect the tool and save it. Copy `canvas_client.py` next to the one you use.

| Cloud | File | Saves to |
|---|---|---|
| AWS | `aws_lambda.py` | S3 |
| Azure | `azure_function.py` | Blob Storage |
| Google Cloud | `gcp_function.py` | Cloud Storage |

They save only tools that passed their checks. A saved tool is code written by AI, so keep the bucket private and have a person read it before anyone uses it.

## The signed message

```
X-Canvas-Event: tool.ready
X-Canvas-Signature: t=1798174414,v1=HEX

{"event": "tool.ready", "id": "...", "run": "...", "state": "done", "version": 1, "works": true, "spent_usd": 0.21}
```

`HEX` is HMAC-SHA256 of `TIME + "." + the exact body`, with your secret. Refuse a wrong signature, or a time more than five minutes old. `message()` in `canvas_client.py` does this. A message can arrive twice, so use `id`, or `run` with `version`, to ignore the second one.

## How this was tested

Webhooks and email were tested with real local servers. The Slack app and the cloud functions were tested with stand-ins for each cloud's own library. None of it has been run yet on a live AWS, Azure, Google Cloud, Slack, Teams, Google Chat or mail account.
