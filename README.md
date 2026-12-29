# Web Answers for Home Assistant

Ask your home who won the last World Cup, whether it will rain at the weekend, or when the next public holiday is. It looks the answer up on the web and says it in one or two sentences, with the name of its source.

Free, without a key and without an account. It works with a language model of your own, and without one.

[![Open your Home Assistant and add this repository to its Marketplace](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=daoudandiaye98-alt&repository=ha-web-answers&category=integration)

Auf Deutsch: [mareliberum.dev/de/home-assistant](https://mareliberum.dev/de/home-assistant)

<img src="https://raw.githubusercontent.com/daoudandiaye98-alt/ha-web-answers/main/images/assist.png" width="480" alt="Home Assistant switches on the kitchen light by itself, then looks up who won the World Cup in 2026 and names Wikipedia as its source">

## What it brings

**A tool for language models.** Every conversation agent that may control your devices (Ollama, OpenAI, Google, Anthropic and others) can look something up from now on. There is nothing to tick: Home Assistant hands the tool over by itself.

**An agent for homes without a language model.** Choose *Web Answers* as the conversation agent of your voice assistant. What your home understands by itself ("Turn on the kitchen light") is still done at home. Only what it does not understand is looked up.

**An action for automations.** `mare_liberum.ask` gives back the answer, its source and a sentence to speak.

## Install

1. Press the button above and confirm **Add custom repository**. The Marketplace asks for a GitHub connection the first time, because this extension is not in its catalog yet.
2. Press **Install**, then **Set up**.
3. Without a language model: open **Settings > Voice assistants**, choose your assistant and set **Web Answers** as its **Conversation agent**.

It needs Home Assistant 2026.10 or later. With HACS (before Home Assistant 2026.11): download it, restart Home Assistant, then add *Web Answers* under **Settings > Devices & services**.

By hand: copy `custom_components/mare_liberum` into the folder `custom_components` of your configuration and restart.

## What leaves your home

Nothing, before somebody asks. A question then goes to the server of [Mare Liberum](https://mareliberum.dev) in Helsinki, with

- the words of the question,
- the language it was asked in,
- the country set in Home Assistant,
- a town, if you typed one in the settings,
- the versions of Home Assistant and of this extension.

No device, no room, no name and no ID of your home goes along. The server sees the internet address of your home, as every server does. Neither the question nor the answer is written down: both stay in memory for ten minutes, so that a repeated question gets the same answer, and are gone. The search services and the web pages see the server, not your home. The language model that reads the pages runs at Hetzner in the EU.

If you use *Web Answers* as the conversation agent, every sentence that your home does not understand by itself is sent, also one that was not meant as a question.

[Privacy policy](https://mareliberum.dev/privacy)

## What it cannot do

- **See or switch anything in your home.** The server gets a question and reads the public web, nothing else.
- **Know whether a page tells the truth.** That is why it names its source with each answer. A program checks that the quote an answer rests on stands on the page word for word, and that no number was made up.
- **Always find an answer.** In a trial with 60 everyday questions in English and German on 29 December 2026, 49 answers were right, one was wrong, and ten times it said that it found nothing. What stands on pages usually takes five to ten seconds; the weather, a holiday or an exchange rate is there in one or two.
- **Read without end.** 40 questions a day for one home are looked up on pages, and all homes share a daily budget. The weather, holidays, the time elsewhere and exchange rates do not count. When it is used up, your assistant says so.

It is made for everyday questions. Do not rely on it for health, law, money or safety.

## Settings

| Setting | What it does |
| --- | --- |
| Town for questions that name none | "What is the weather tomorrow?" then means this town. Without one, the assistant asks you for which place |
| Give it to language models as a tool | On by default. Turn it off to use only the agent and the action |
| Say the source after each answer | On by default |

## In automations

```yaml
actions:
  - action: mare_liberum.ask
    data:
      question: When is the next public holiday?
    response_variable: found
  - action: assist_satellite.announce
    target:
      entity_id: assist_satellite.kitchen
    data:
      message: "{{ found.speech }}"
```

| Field | What it holds |
| --- | --- |
| `state` | `answered`, `place_needed`, `reading`, `share_used`, `asleep` or `not_found` |
| `answer` | The answer, or nothing |
| `source`, `url` | Where it stands |
| `certain` | `false` where the pages hold it only in part |
| `speech` | A sentence to speak, whatever the state |

`place` and `language` may be given as well.

## Languages

The dialogs and sentences are in English, German, French, Spanish, Italian, Dutch and Polish. English and German are tried most. School holidays are known for Germany only.

A mistake in one of the translations, or your language is missing? The files are in [`translations`](custom_components/mare_liberum/translations), and corrections are welcome.

## If something does not work

- **A small language model answers from memory.** Say "look it up". Small models trust their memory too much.
- **"This is taking longer than usual."** Ask the same again a moment later: the answer is then there.
- **Something else.** [Open an issue](https://github.com/daoudandiaye98-alt/ha-web-answers/issues) with the question you asked, the answer and your version of Home Assistant. Diagnostics contain your settings without the town, and no question.

## Remove it

Delete *Web Answers* under **Settings > Devices & services**, then remove it in the Marketplace. Nothing of you is left on the server.

## Tests

Tested with Home Assistant 2026.10, 2026.11 and 2026.12:

```sh
pip install homeassistant pytest-homeassistant
python tests/requirements.py | pip install -r /dev/stdin
pytest
```

[MIT licence](LICENSE). Made by [Mare Liberum](https://mareliberum.dev), not affiliated with Home Assistant or the Open Home Foundation.
